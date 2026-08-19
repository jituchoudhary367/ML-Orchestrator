import logging
import os
import sys
import uuid
from datetime import datetime

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend module can be imported
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.database.base import Base
from app.database.models import Dataset, Project
from app.events.outbox import EventOutbox
from app.orchestrator.executor import PipelineExecutor

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("autonomous_test")

def run_test():
    logger.info("Starting Fully Autonomous & Self-Healing Verification Test")
    
    # 1. Setup in-memory DB for the test
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    
    # 2. Create a test project and dataset
    project_id = str(uuid.uuid4())
    project = Project(
        id=project_id,
        name="Self-Healing Test",
        objective="Predict target",
        status="created"
    )
    db.add(project)
    
    dataset_id = str(uuid.uuid4())
    # We will create a dataset with NaN values to trigger the 'nan' -> 're_impute' fix pattern in self_healer
    dataset_path = "test_healing_dataset.csv"
    df = pd.DataFrame({
        "feature1": [1.0, 2.0, None, 4.0, 5.0],
        "target": [0, 1, 0, 1, 0]
    })
    df.to_csv(dataset_path, index=False)
    
    dataset = Dataset(
        id=dataset_id,
        project_id=project_id,
        filename="test_healing_dataset.csv",
        file_path=dataset_path,
        created_at=datetime.utcnow()
    )
    db.add(dataset)
    db.commit()
    
    logger.info(f"Created project {project_id} and dataset {dataset_path} with deliberate NaN values.")
    
    # 3. Initialize Executor and run
    # To simulate the failure, the analyst or cleaning agent should raise an error
    # Let's mock the CleaningAgent's run method to raise a ValueError("found nan values") on the first try
    
    from app.agents.cleaning_agent import CleaningAgent
    original_run = CleaningAgent.run
    
    call_count = 0
    def failing_run(self, state):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            logger.info("Mock CleaningAgent: Deliberately raising error on first run to trigger self-healing.")
            raise ValueError("Found nan values in the dataset! Cannot proceed without imputation.")
        return original_run(self, state)
        
    CleaningAgent.run = failing_run
    
    executor = PipelineExecutor(db)
    
    try:
        logger.info("Executing pipeline...")
        # Run in same thread for test purposes, executor normally runs synchronously in its own thread anyway
        executor.execute(project_id)
        
        # 4. Check results
        db.refresh(project)
        logger.info(f"Pipeline finished with project status: {project.status}")
        
        # Check outbox events for the healing process
        events = db.query(EventOutbox).order_by(EventOutbox.created_at.asc()).all()
        
        healed = False
        for ev in events:
            logger.info(f"Event: {ev.event_type}")
            if ev.event_type == "workflow.stage.failed":
                logger.info(f"  Detected failure: {ev.payload}")
            if ev.event_type == "workflow.stage.healing":
                logger.info(f"  Detected healing action: {ev.payload}")
                healed = True
                
        if healed and project.status == "done":
            logger.info("✅ TEST PASSED: Pipeline successfully autonomously healed and completed.")
        else:
            logger.error("❌ TEST FAILED: Pipeline did not heal or did not complete.")
            
    finally:
        # Cleanup
        CleaningAgent.run = original_run
        if os.path.exists(dataset_path):
            os.remove(dataset_path)

if __name__ == "__main__":
    run_test()
