"""AWS Secrets Manager service."""
import json
import logging

import boto3
from botocore.exceptions import ClientError

from config import settings

logger = logging.getLogger(__name__)

class SecretsManager:
    def __init__(self):
        self.region_name = settings.AWS_REGION
        self.client = None
        
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            try:
                self.client = boto3.client(
                    service_name='secretsmanager',
                    region_name=self.region_name,
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                )
            except Exception as e:
                logger.warning(f"Could not initialize AWS Secrets Manager: {e}")

    def get_secret(self, secret_name: str) -> dict | None:
        """Retrieve a secret from AWS Secrets Manager."""
        if not self.client:
            logger.warning("AWS Secrets Manager client not initialized, skipping get_secret")
            return None

        try:
            get_secret_value_response = self.client.get_secret_value(
                SecretId=secret_name
            )
        except ClientError as e:
            logger.error(f"Error retrieving secret {secret_name}: {e}")
            return None
        else:
            if 'SecretString' in get_secret_value_response:
                secret = get_secret_value_response['SecretString']
                try:
                    return json.loads(secret)
                except json.JSONDecodeError:
                    return {"value": secret}
            else:
                return {"value": get_secret_value_response['SecretBinary']}

    def set_secret(self, secret_name: str, secret_value: dict | str) -> bool:
        """Create or update a secret in AWS Secrets Manager."""
        if not self.client:
            return False
            
        secret_string = json.dumps(secret_value) if isinstance(secret_value, dict) else secret_value
            
        try:
            # Check if exists
            self.client.describe_secret(SecretId=secret_name)
            
            # Update existing
            self.client.put_secret_value(
                SecretId=secret_name,
                SecretString=secret_string
            )
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                # Create new
                try:
                    self.client.create_secret(
                        Name=secret_name,
                        SecretString=secret_string
                    )
                    return True
                except Exception as ce:
                    logger.error(f"Error creating secret {secret_name}: {ce}")
                    return False
            logger.error(f"Error updating secret {secret_name}: {e}")
            return False

secrets_manager = SecretsManager()
