"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { ArrowRight, Brain, Shield, RefreshCcw, Code2, Lock, Layers, GitBranch, Search, Wrench, Box, Zap, LineChart, CheckCircle, UploadCloud, Activity, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { motion, AnimatePresence } from "framer-motion";

const AGENTS_DATA = [
  {
    id: "planner",
    name: "Planner",
    desc: "Strategic planning & orchestration",
    fullDesc: "The core orchestrator of the entire pipeline. It analyzes the user objective and dataset, breaking down the problem into a strategic execution graph, routing tasks to specialized agents.",
    icon: GitBranch,
    capabilities: ["Task Breakdown", "Agent Routing", "Graph Execution State"],
    log: "> [Planner] Analyzing objective...\n> [Planner] Building LangGraph execution plan...\n> [Planner] Routing to Analyst agent... DONE"
  },
  {
    id: "analyst",
    name: "Analyst",
    desc: "Data understanding & profiling",
    fullDesc: "Performs deep exploratory data analysis (EDA). It profiles the dataset for distributions, missing values, correlations, and anomalies, passing a comprehensive statistical report to downstream agents.",
    icon: Search,
    capabilities: ["Statistical Profiling", "Anomaly Detection", "Correlation Mapping"],
    log: "> [Analyst] Scanning 45,211 rows...\n> [Analyst] Detected 2.4% missing values in 'Age'.\n> [Analyst] EDA report generated... DONE"
  },
  {
    id: "cleaner",
    name: "Cleaner",
    desc: "Cleans & prepares the data",
    fullDesc: "Executes robust data cleaning pipelines. It handles missing value imputation, outlier clipping, and data type inference to ensure a pristine dataset for training.",
    icon: Wrench,
    capabilities: ["Automated Imputation", "Outlier Mitigation", "Type Casting"],
    log: "> [Cleaner] Applying Median Imputer to 'Age'...\n> [Cleaner] Clipping outliers in 'Income' (IQR method)...\n> [Cleaner] Data validation passed... DONE"
  },
  {
    id: "feature-engineer",
    name: "Feature Engineer",
    desc: "Builds powerful features",
    fullDesc: "Synthesizes new predictive signals from raw data. It automatically applies transformations, binning, encodings, and domain-specific heuristics to maximize model performance.",
    icon: Layers,
    capabilities: ["Polynomial Expansion", "Target Encoding", "Dimensional Reduction"],
    log: "> [Feature Eng] Generating polynomial features...\n> [Feature Eng] Applying PCA to high-cardinality groups...\n> [Feature Eng] 14 new features created... DONE"
  },
  {
    id: "selector",
    name: "Model Selector",
    desc: "Selects best algorithms",
    fullDesc: "Evaluates the data characteristics and objective to recommend the optimal set of machine learning algorithms for the task, balancing speed, accuracy, and interpretability.",
    icon: Box,
    capabilities: ["Algorithm Matching", "Baseline Scoring", "Ensemble Planning"],
    log: "> [Selector] Objective: Binary Classification.\n> [Selector] Recommending: XGBoost, LightGBM, Random Forest.\n> [Selector] Algorithm matrix locked... DONE"
  },
  {
    id: "trainer",
    name: "Trainer",
    desc: "Trains & optimizes models",
    fullDesc: "The powerhouse of the system. It handles distributed model training, hyperparameter tuning via bayesian optimization, and cross-validation to ensure robust generalization.",
    icon: Zap,
    capabilities: ["Hyperparameter Tuning", "Cross-Validation", "Distributed Compute"],
    log: "> [Trainer] Initiating Optuna study (50 trials)...\n> [Trainer] Trial 12 finished with AUC: 0.942.\n> [Trainer] Best model saved (XGBoost_v4)... DONE"
  },
  {
    id: "evaluator",
    name: "Evaluator",
    desc: "Evaluates & explains performance",
    fullDesc: "Rigorously tests the trained model against holdout sets. It generates comprehensive metrics, confusion matrices, and SHAP-based feature importance for total explainability.",
    icon: LineChart,
    capabilities: ["Metrics Generation", "SHAP Explainability", "Bias Detection"],
    log: "> [Evaluator] Running predictions on test set...\n> [Evaluator] Final AUC: 0.945. Precision: 0.88.\n> [Evaluator] SHAP values computed... DONE"
  },
  {
    id: "reviewer",
    name: "Reviewer",
    desc: "Quality gates & human approval",
    fullDesc: "Acts as the final safeguard before deployment. It checks performance thresholds, fairness constraints, and waits for manual human-in-the-loop approval if configured.",
    icon: CheckCircle,
    capabilities: ["Threshold Gates", "Fairness Auditing", "Human-in-the-loop"],
    log: "> [Reviewer] Model meets 0.90 AUC threshold.\n> [Reviewer] Fairness audit passed (p-value > 0.05).\n> [Reviewer] Awaiting final human sign-off... APPROVED"
  },
  {
    id: "deployer",
    name: "Deployer",
    desc: "Containerizes & deploys models",
    fullDesc: "Takes the approved model artifact, packages it into a production-ready Docker container with a high-performance inference API (FastAPI), and deploys it to the cluster.",
    icon: UploadCloud,
    capabilities: ["Dockerization", "API Generation", "Cluster Scaling"],
    log: "> [Deployer] Packaging model.pkl & dependencies...\n> [Deployer] Building Docker image (infer:v1)...\n> [Deployer] Container running on port 8080... DONE"
  },
  {
    id: "monitor",
    name: "Monitor",
    desc: "Observes & detects data drift",
    fullDesc: "Continuously observes the model in production. It tracks inference latency, data drift, and concept drift, alerting the system if performance begins to degrade over time.",
    icon: Activity,
    capabilities: ["Drift Detection", "Latency Tracking", "Alert Routing"],
    log: "> [Monitor] Health check: OK (24ms latency).\n> [Monitor] Analyzing recent 1,000 requests for drift...\n> [Monitor] Feature drift detected in 'Income'. Alerting Planner."
  },
  {
    id: "healer",
    name: "Self Healer",
    desc: "Detects issues & auto-recovers",
    fullDesc: "The autonomous maintenance worker. When the Monitor detects drift or failure, the Self Healer automatically triggers a pipeline retrain or rolls back to the previous stable model.",
    icon: Shield,
    capabilities: ["Automated Retraining", "Model Rollback", "State Recovery"],
    log: "> [Self Healer] Received drift alert from Monitor.\n> [Self Healer] Initiating automated retrain pipeline...\n> [Self Healer] Fallback activated to model_v3 in the interim."
  }
];

export default function LandingPage() {
  const { user } = useAuth();
  const [isAgentsModalOpen, setIsAgentsModalOpen] = useState(false);
  const [activeAgentId, setActiveAgentId] = useState(AGENTS_DATA[0].id);

  const activeAgent = AGENTS_DATA.find(a => a.id === activeAgentId) || AGENTS_DATA[0];

  // Subtle parallax
  const [mousePosition, setMousePosition] = useState({ x: 0, y: 0 });

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      // Very restrained movement
      const x = (e.clientX / window.innerWidth - 0.5) * 10;
      const y = (e.clientY / window.innerHeight - 0.5) * 10;
      setMousePosition({ x, y });
    };

    // Only apply if the user hasn't requested reduced motion
    const mediaQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (!mediaQuery.matches) {
      window.addEventListener('mousemove', handleMouseMove);
    }

    return () => window.removeEventListener('mousemove', handleMouseMove);
  }, []);

  return (
    <div className="flex flex-col min-h-screen bg-[#0b0c0d] text-white selection:bg-orange-500/30">

      {/* 3. HEADER */}
      <header className="sticky top-0 z-50 flex items-center justify-between px-6 py-4 bg-[#0b0c0d]/90 backdrop-blur-md border-b border-[#222]">
        <div className="flex items-center gap-10">
          <Link href="/" className="flex items-center gap-2 group">
            <img src="/logo.png" alt="ML Orchestrator" className="w-7 h-7 object-contain" />
            <span className="text-sm font-semibold tracking-wider text-white group-hover:text-white/90 transition-colors">
              <span className="text-[#f97316]">ML</span> Orchestrator
            </span>
          </Link>

          <nav className="hidden lg:flex items-center gap-6">
            <Link href="#product" className="text-xs font-medium text-gray-400 hover:text-white transition-colors">Product</Link>
            <Link href="#how-it-works" className="text-xs font-medium text-gray-400 hover:text-white transition-colors">How It Works</Link>
            <Link href="#features" className="text-xs font-medium text-gray-400 hover:text-white transition-colors">Features</Link>
            <Link href="#agents" className="text-xs font-medium text-gray-400 hover:text-white transition-colors">Agents</Link>
          </nav>
        </div>

        <div className="flex items-center gap-4">
          {!user && (
            <Link href="/login" className="text-xs font-medium text-gray-300 hover:text-white transition-colors">
              Sign in
            </Link>
          )}
          <Link href={user ? "/dashboard" : "/login"}>
            <Button size="sm">
              Launch App
            </Button>
          </Link>
        </div>
      </header>

      <main className="flex-1 flex flex-col items-center w-full">

        {/* 4. HERO */}
        <section id="product" className="w-full max-w-7xl px-6 pt-10 pb-12 grid lg:grid-cols-2 gap-12 items-start">
          {/* Left: Text */}
          <div className="flex flex-col items-center lg:items-start text-center lg:text-left z-10 mt-4 lg:mt-8">
            <motion.h1
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
              className="text-5xl md:text-6xl lg:text-7xl font-medium mb-6 leading-[1.05] tracking-tight"
            >
              Your Autonomous<br />
              <span className="text-[#f97316]">ML Engineer.</span>
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
              className="text-lg md:text-xl max-w-xl mb-10 font-light text-gray-400 leading-relaxed"
            >
              Turn raw data into production-ready machine learning systems. Simply upload a dataset, describe your objective, and let specialized AI agents orchestrate the entire lifecycle.
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.2, ease: [0.16, 1, 0.3, 1] }}
              className="flex flex-wrap items-center justify-center lg:justify-start gap-4"
            >
              <Link href={user ? "/dashboard" : "/login"}>
                <Button size="lg">
                  Launch ML Orchestrator
                </Button>
              </Link>
              <a
                href="#how-it-works"
                className="px-6 py-3 rounded text-sm font-semibold border border-[#333] bg-[#111] text-gray-200 hover:bg-[#1a1a1a] transition-colors"
              >
                Explore the Platform
              </a>
            </motion.div>
          </div>

          {/* Right: Isometric Image */}
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.8, delay: 0.3, ease: [0.16, 1, 0.3, 1] }}
            className="w-full relative min-h-[400px] lg:min-h-[500px] flex items-start justify-center -mx-6 lg:mx-0"
          >
            <motion.div
              animate={{ x: mousePosition.x, y: mousePosition.y }}
              transition={{ type: "spring", stiffness: 50, damping: 20, mass: 1 }}
              className="relative w-full h-full max-w-[800px] mx-auto aspect-[4/3]"
            >
              <Image
                src="/images/image3.png"
                alt="ML Orchestrator Isometric Dashboard"
                fill
                priority
                className="object-contain drop-shadow-[0_0_40px_rgba(249,115,22,0.15)]"
                sizes="(max-width: 768px) 100vw, 50vw"
              />
            </motion.div>
          </motion.div>
        </section>

        {/* 5. HERO CAPABILITY STRIP */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.5 }}
          className="w-full max-w-5xl px-6 py-6"
        >
          <div className="relative flex flex-col md:flex-row justify-between items-start md:items-center w-full gap-8 md:gap-0 mt-4">
            
            {/* Background connecting line (visible on desktop) */}
            <div className="hidden md:block absolute top-[22px] left-0 w-full h-[1px] bg-white/5 -z-10 overflow-hidden">
              <motion.div
                className="absolute top-0 left-0 h-full w-[150px] bg-gradient-to-r from-transparent via-[#f97316] to-transparent opacity-50"
                animate={{ x: ["-150px", "1000px"] }}
                transition={{ repeat: Infinity, duration: 4, ease: "linear" }}
              />
            </div>

            {/* Node 1 */}
            <div className="flex flex-col items-center bg-black px-2 md:px-4 z-10 mx-auto md:mx-0 group">
              <div className="relative mb-3">
                <div className="absolute inset-0 bg-[#f97316]/20 blur-md rounded-full transition-all group-hover:bg-[#f97316]/40" />
                <div className="relative bg-[#111] border border-[#f97316]/30 p-2.5 rounded-full">
                  <Brain className="w-4 h-4 text-[#f97316]" />
                </div>
              </div>
              <div className="text-center">
                <p className="text-[0.65rem] md:text-xs font-mono text-white tracking-widest uppercase mb-1">11 Specialized Agents</p>
                <p className="text-[0.55rem] md:text-[0.6rem] text-gray-400 font-light tracking-wide uppercase">Coordinated intelligence</p>
              </div>
            </div>

            {/* Node 2 */}
            <div className="flex flex-col items-center bg-black px-2 md:px-4 z-10 mx-auto md:mx-0 group mt-4 md:mt-0">
              <div className="relative mb-3">
                <div className="absolute inset-0 bg-[#f97316]/15 blur-md rounded-full transition-all group-hover:bg-[#f97316]/40" />
                <div className="relative bg-[#111] border border-[#f97316]/20 p-2.5 rounded-full">
                  <RefreshCcw className="w-4 h-4 text-[#f97316]" />
                </div>
              </div>
              <div className="text-center">
                <p className="text-[0.65rem] md:text-xs font-mono text-white/90 tracking-widest uppercase mb-1">Real-Time Execution</p>
                <p className="text-[0.55rem] md:text-[0.6rem] text-gray-500 font-light tracking-wide uppercase">Events stream live</p>
              </div>
            </div>

            {/* Node 3 */}
            <div className="flex flex-col items-center bg-black px-2 md:px-4 z-10 mx-auto md:mx-0 group mt-4 md:mt-0">
              <div className="relative mb-3">
                <div className="absolute inset-0 bg-[#f97316]/10 blur-md rounded-full transition-all group-hover:bg-[#f97316]/40" />
                <div className="relative bg-[#111] border border-[#f97316]/15 p-2.5 rounded-full">
                  <Shield className="w-4 h-4 text-[#f97316]" />
                </div>
              </div>
              <div className="text-center">
                <p className="text-[0.65rem] md:text-xs font-mono text-white/80 tracking-widest uppercase mb-1">Self-Healing Pipelines</p>
                <p className="text-[0.55rem] md:text-[0.6rem] text-gray-500 font-light tracking-wide uppercase">Detect. Recover. Continue.</p>
              </div>
            </div>

            {/* Node 4 */}
            <div className="flex flex-col items-center bg-[#0a0a0a] px-2 md:px-4 z-10 mx-auto md:mx-0 group mt-4 md:mt-0">
              <div className="relative mb-3">
                <div className="absolute inset-0 bg-[#f97316]/5 blur-md rounded-full transition-all group-hover:bg-[#f97316]/40" />
                <div className="relative bg-[#111] border border-[#f97316]/10 p-2.5 rounded-full">
                  <Code2 className="w-4 h-4 text-[#f97316]" />
                </div>
              </div>
              <div className="text-center">
                <p className="text-[0.65rem] md:text-xs font-mono text-white/70 tracking-widest uppercase mb-1">Production Ready</p>
                <p className="text-[0.55rem] md:text-[0.6rem] text-gray-600 font-light tracking-wide uppercase">Built for real workloads</p>
              </div>
            </div>

          </div>
        </motion.section>

        {/* 6. HOW IT WORKS */}
        <section id="how-it-works" className="w-full max-w-[1400px] px-6 py-8 border-t border-[#222] flex flex-col items-center">
          <motion.div
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            transition={{ duration: 0.8 }}
            className="w-full relative flex justify-center mt-12"
          >
            {/* The single 6-step strip image containing the text and title */}
            <img
              src="/images/image1.png"
              alt="ML Orchestrator Steps: Describe, Analyze, Build, Evaluate, Deploy, Monitor"
              className="w-full h-auto object-contain max-w-[1150px]"
            />
          </motion.div>
        </section>

        {/* 8. AUTONOMOUS AGENTS SECTION */}
        <section id="agents" className="w-full max-w-7xl px-6 py-16 border-t border-[#222] grid lg:grid-cols-2 gap-12 items-start">
          {/* Left: Text */}
          <motion.div
            initial={{ opacity: 0, x: -30 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            transition={{ duration: 0.6 }}
            className="flex flex-col items-start text-left mt-4 lg:mt-8"
          >
            <span className="text-[0.6rem] font-mono uppercase tracking-[0.2em] text-[#f97316] mb-4 block">Autonomous Agents</span>
            <h2 className="text-4xl md:text-5xl font-medium mb-6 text-white leading-tight">
              A Team of 11 AI Agents.<br />One Unified Mission.
            </h2>
            <p className="text-sm font-light text-gray-400 max-w-lg mb-8 leading-relaxed">
              Each agent specializes in a distinct stage of the ML lifecycle, collaborating through LangGraph to deliver reliable, production-grade machine-learning workflows.
            </p>
            <button
              onClick={() => setIsAgentsModalOpen(true)}
              className="group flex w-fit items-center gap-2 px-6 py-3 rounded text-sm font-semibold border border-[#333] bg-[#111] text-gray-200 hover:border-[#f97316] transition-colors"
            >
              Meet the Agents <ArrowRight className="w-4 h-4 text-[#f97316] group-hover:translate-x-1 transition-transform" />
            </button>
          </motion.div>

          {/* Right: Agents Image */}
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            whileInView={{ opacity: 1, scale: 1 }}
            viewport={{ once: true, margin: "-100px" }}
            transition={{ duration: 0.8 }}
            className="w-full relative min-h-[400px] lg:min-h-[500px] flex items-start justify-center"
          >
            <div className="relative w-full h-full max-w-[700px] aspect-[4/3] group">
              <Image
                src="/images/image2.png"
                alt="Autonomous Agents Ring"
                fill
                className="object-contain drop-shadow-[0_0_60px_rgba(249,115,22,0.1)] group-hover:scale-105 transition-transform duration-700 ease-out"
                sizes="(max-width: 768px) 100vw, 50vw"
              />
            </div>
          </motion.div>
        </section>

        {/* 10. FEATURES SECTION */}
        <section id="features" className="w-full max-w-[1400px] px-6 py-16 border-t border-[#222] flex flex-col items-center">
          <motion.div
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-100px" }}
            transition={{ duration: 0.8 }}
            className="w-full relative flex justify-center"
          >
            <img
              src="/images/image4.png"
              alt="ML Orchestrator Features: Real-time Execution, Model Tracking, Self-Healing, Local Deployment, Secure & Enterprise"
              className="w-full h-auto object-contain max-w-[1200px]"
            />
          </motion.div>
        </section>

        {/* 12. FINAL CTA */}
        <section className="w-full max-w-4xl px-6 py-20 text-center border-t border-[#222]">
          <h2 className="text-3xl md:text-4xl lg:text-5xl font-medium mb-6 text-white tracking-tight">
            Stop stitching together your ML workflow.
          </h2>
          <p className="text-sm md:text-base mb-10 max-w-xl mx-auto text-gray-400 font-light">
            Join the technical workstation for autonomous machine-learning operations.
          </p>
          <Link href={user ? "/dashboard" : "/login"}>
            <Button size="lg" className="shadow-[0_0_30px_rgba(249,115,22,0.3)] mx-auto">
              Launch ML Orchestrator
            </Button>
          </Link>
        </section>
      </main>

      {/* 13. FOOTER */}
      <footer className="w-full border-t border-[#222] py-12 px-6 bg-[#0b0c0d]">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row justify-between items-center gap-6">
          <div className="flex items-center gap-2">
            <img src="/logo.png" alt="ML Orchestrator" className="w-6 h-6 object-contain" />
            <span className="text-xs font-semibold tracking-widest text-white uppercase"><span className="text-[#f97316]">ML</span> Orchestrator</span>
          </div>

          <nav className="flex flex-wrap justify-center gap-6">
            <Link href="#product" className="text-[0.65rem] font-mono uppercase tracking-widest text-gray-500 hover:text-white transition-colors">Product</Link>
            <Link href="#how-it-works" className="text-[0.65rem] font-mono uppercase tracking-widest text-gray-500 hover:text-white transition-colors">How It Works</Link>
            <Link href="#features" className="text-[0.65rem] font-mono uppercase tracking-widest text-gray-500 hover:text-white transition-colors">Features</Link>
            <Link href="#agents" className="text-[0.65rem] font-mono uppercase tracking-widest text-gray-500 hover:text-white transition-colors">Agents</Link>
          </nav>

          <div className="flex items-center gap-6">
            {!user && (
              <Link href="/login" className="text-[0.65rem] font-mono uppercase tracking-widest text-gray-500 hover:text-white transition-colors">
                Sign In
              </Link>
            )}
            <Link href={user ? "/dashboard" : "/login"} className="text-[0.65rem] font-mono uppercase tracking-widest text-[#f97316] hover:text-[#ea580c] transition-colors">
              Launch App
            </Link>
          </div>
        </div>
      </footer>

      {/* AGENTS SHOWCASE MODAL */}
      <AnimatePresence>
        {isAgentsModalOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-[100] flex items-center justify-center p-4 sm:p-6 bg-[#0b0c0d]/80 backdrop-blur-xl"
            onClick={() => setIsAgentsModalOpen(false)}
          >
            <motion.div
              initial={{ scale: 0.95, y: 20 }}
              animate={{ scale: 1, y: 0 }}
              exit={{ scale: 0.95, y: 20 }}
              onClick={(e) => e.stopPropagation()}
              className="relative w-full max-w-6xl h-[90vh] flex flex-col bg-[#0b0c0d] border border-[#333] rounded-2xl shadow-[0_0_50px_rgba(0,0,0,0.8)] overflow-hidden"
            >
              {/* Header */}
              <div className="flex-none p-6 sm:p-10 pb-6 border-b border-[#222] relative bg-[#111]">
                <button
                  onClick={() => setIsAgentsModalOpen(false)}
                  className="absolute top-8 right-8 p-2 rounded-full bg-[#222] hover:bg-[#f97316] text-gray-400 hover:text-[#0b0c0d] transition-colors z-50"
                >
                  <X className="w-5 h-5" />
                </button>

                <div className="text-center">
                  <span className="text-[0.65rem] font-mono uppercase tracking-[0.2em] text-[#f97316] mb-3 block">The Core Team</span>
                  <h2 className="text-3xl md:text-4xl font-medium text-white tracking-tight">Meet Your Autonomous Agents</h2>
                </div>
              </div>

              {/* Content */}
              <div className="flex-1 overflow-hidden flex flex-col lg:flex-row bg-[#0b0c0d]">
                {/* Left Panel: Roster (Scrollable) */}
                <div className="w-full lg:w-[35%] flex flex-col gap-2 p-6 lg:p-10 overflow-y-auto hide-scrollbar border-r border-[#222] bg-[#111]/50 relative z-10">
                  {AGENTS_DATA.map((agent) => {
                    const isActive = activeAgentId === agent.id;
                    return (
                      <button
                        key={agent.id}
                        onClick={() => setActiveAgentId(agent.id)}
                        className={`flex flex-shrink-0 items-center gap-4 p-4 rounded-xl text-left transition-all duration-300 relative overflow-hidden ${isActive ? 'bg-[#f97316]/5 border border-[#f97316]/30' : 'bg-transparent border border-transparent hover:bg-[#222]/50'}`}
                      >
                        {isActive && <div className="absolute left-0 top-0 bottom-0 w-1 bg-[#f97316] rounded-l-xl" />}
                        <div className={`w-12 h-12 rounded-xl flex items-center justify-center transition-all ${isActive ? 'bg-[#f97316] shadow-[0_0_15px_rgba(249,115,22,0.4)]' : 'bg-[#222]'}`}>
                          <agent.icon className={`w-6 h-6 transition-colors ${isActive ? 'text-[#0b0c0d]' : 'text-gray-400'}`} />
                        </div>
                        <div>
                          <h3 className={`text-base font-semibold mb-1 transition-colors ${isActive ? 'text-white' : 'text-gray-400'}`}>{agent.name}</h3>
                          <p className={`text-[0.65rem] uppercase tracking-wider font-mono transition-colors ${isActive ? 'text-[#f97316]' : 'text-gray-600'}`}>{agent.desc}</p>
                        </div>
                      </button>
                    );
                  })}
                </div>

                {/* Right Panel: Deep Dive */}
                <div className="w-full lg:w-[65%] flex flex-col p-6 sm:p-12 relative overflow-y-auto hide-scrollbar">
                  <AnimatePresence mode="wait">
                    <motion.div
                      key={activeAgent.id}
                      initial={{ opacity: 0, x: 20 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -20 }}
                      transition={{ duration: 0.3 }}
                      className="flex flex-col h-full z-10 relative max-w-2xl mx-auto w-full"
                    >
                      <div className="flex items-center gap-6 mb-10">
                        <div className="w-24 h-24 flex-shrink-0 rounded-2xl bg-gradient-to-br from-[#f97316]/20 to-transparent border border-[#f97316]/30 flex items-center justify-center shadow-[0_0_40px_rgba(249,115,22,0.15)] relative overflow-hidden">
                          <div className="absolute inset-0 bg-[#f97316]/10 animate-pulse" />
                          <activeAgent.icon className="w-12 h-12 text-[#f97316] relative z-10" />
                        </div>
                        <div className="flex-1">
                          <h2 className="text-4xl font-medium text-white mb-3 tracking-tight">{activeAgent.name}</h2>
                          <div className="inline-block px-3 py-1.5 rounded bg-[#f97316]/10 border border-[#f97316]/20">
                            <span className="text-[0.65rem] font-mono text-[#f97316] uppercase tracking-widest">{activeAgent.desc}</span>
                          </div>
                        </div>
                      </div>

                      <p className="text-gray-300 font-light leading-relaxed mb-12 text-lg">
                        {activeAgent.fullDesc}
                      </p>

                      <div className="mb-12">
                        <h4 className="text-[0.65rem] font-semibold text-gray-500 uppercase tracking-widest mb-6 flex items-center gap-4">
                          <span>Key Capabilities</span>
                          <div className="h-[1px] flex-1 bg-[#222]" />
                        </h4>
                        <div className="flex flex-wrap gap-3">
                          {activeAgent.capabilities.map((cap) => (
                            <div key={cap} className="px-5 py-2.5 rounded-full border border-[#333] bg-[#111] text-xs text-gray-300 font-medium hover:border-[#f97316]/50 transition-colors cursor-default">
                              {cap}
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="mt-auto bg-[#0b0c0d] border border-[#222] rounded-xl p-6 relative overflow-hidden group shadow-2xl">
                        <div className="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-transparent via-[#f97316]/50 to-transparent opacity-30 group-hover:opacity-100 transition-opacity duration-700" />
                        <div className="flex items-center justify-between mb-6 border-b border-[#222] pb-4">
                          <div className="flex items-center gap-2">
                            <div className="w-3 h-3 rounded-full bg-[#ff5f56]" />
                            <div className="w-3 h-3 rounded-full bg-[#ffbd2e]" />
                            <div className="w-3 h-3 rounded-full bg-[#27c93f]" />
                            <span className="text-[0.65rem] font-mono text-gray-500 ml-3">agent_execution.log</span>
                          </div>
                          <div className="flex items-center gap-2 text-[0.65rem] font-mono text-gray-500">
                            <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
                            LIVE
                          </div>
                        </div>
                        <pre className="text-[0.7rem] sm:text-xs font-mono text-emerald-400 whitespace-pre-wrap leading-loose">
                          {activeAgent.log}
                        </pre>
                      </div>
                    </motion.div>
                  </AnimatePresence>

                  {/* Decorative background logo/icon */}
                  <div className="absolute -bottom-20 -right-20 text-[#111] opacity-20 pointer-events-none transition-all duration-700 blur-[2px]">
                    <activeAgent.icon className="w-[400px] h-[400px]" />
                  </div>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
