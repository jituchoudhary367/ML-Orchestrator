"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Project, Dataset, MLModel } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";
import {
  Plus, CheckCircle2, XCircle, ArrowRight,
  Database, Brain, Activity, UploadCloud, ChevronRight,
  Play, FileText, Box, BarChart2, Bell
} from "lucide-react";
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ComposedChart
} from "recharts";

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";

import { formatDuration } from "@/lib/utils";

// --- Mock Data for Charts ---
const sparklineDataProjects = Array.from({ length: 15 }, () => ({ value: 10 + Math.random() * 5 }));
const sparklineDataDatasets = Array.from({ length: 15 }, () => ({ value: 20 + Math.random() * 10 }));
const sparklineDataModels = Array.from({ length: 15 }, () => ({ value: 5 + Math.random() * 3 }));
const sparklineDataPipelines = Array.from({ length: 15 }, () => ({ value: Math.random() * 10 }));
const sparklineDataSuccess = Array.from({ length: 15 }, () => ({ value: 80 + Math.random() * 15 }));
const sparklineDataHealth = Array.from({ length: 15 }, () => ({ value: 95 + Math.random() * 5 }));

const pipelineActivityData = [
  { name: "May 15", runs: 15, success: 75 },
  { name: "May 16", runs: 23, success: 85 },
  { name: "May 17", runs: 28, success: 92 },
  { name: "May 18", runs: 18, success: 78 },
  { name: "May 19", runs: 35, success: 95 },
  { name: "May 20", runs: 20, success: 88 },
  { name: "May 21", runs: 25, success: 90 },
];

const mockSystemEvents = [
  { time: "10:24:15", text: "Pipeline \"Fraud Detection Model\" started by Arjun Patel", type: "Pipeline", color: "text-orange-500", dot: "bg-orange-500" },
  { time: "10:24:12", text: "Dataset \"customers_v2.csv\" uploaded by Sneha Gupta", type: "Dataset", color: "text-green-500", dot: "bg-green-500" },
  { time: "10:24:08", text: "Model \"XGBoost v2.1\" registered in staging", type: "Model", color: "text-emerald-500", dot: "bg-emerald-500" },
  { time: "10:24:05", text: "Data drift detected in \"Sales Forecasting Pipeline\"", type: "Monitoring", color: "text-emerald-500", dot: "bg-emerald-500" },
  { time: "10:24:01", text: "Pipeline \"Image Classification Training\" failed at Trainer", type: "Pipeline", color: "text-red-500", dot: "bg-red-500" },
];

const mockActivePipelines = [
  { name: "Fraud Detection Model", stage: "Analyst", progress: 45, initials: "AP", color: "bg-orange-500" },
  { name: "Document Analysis Pipeline", stage: "Cleaner", progress: 60, initials: "SG", color: "bg-blue-500" },
  { name: "Sentiment Analysis", stage: "Feature Engineer", progress: 75, initials: "RK", color: "bg-orange-500" },
  { name: "Time Series Forecasting", stage: "Model Trainer", progress: 30, initials: "JC", color: "bg-green-500" },
  { name: "Recommendation Engine", stage: "Evaluator", progress: 55, initials: "AP", color: "bg-orange-500" },
];

// Custom Tooltip for charts
const CustomTooltip = ({ active, payload, label }: any) => {
  if (active && payload && payload.length) {
    return (
      <div className="bg-[#111] border border-[#222] p-2 rounded shadow-xl text-xs">
        <p className="text-white/50 mb-1">{label}</p>
        {payload.map((entry: any, index: number) => (
          <p key={index} style={{ color: entry.color }} className="font-semibold">
            {entry.name}: {entry.value}
          </p>
        ))}
      </div>
    );
  }
  return null;
};

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [datasetsTotal, setDatasetsTotal] = useState<number>(24);
  const [modelsTotal, setModelsTotal] = useState<number>(8);
  const [loading, setLoading] = useState(true);

  // Real-time Event Feed
  const [systemEvents, setSystemEvents] = useState(mockSystemEvents);

  useEffect(() => {
    Promise.all([
      api.listProjects(),
    ])
      .then(([projRes]) => {
        setProjects(projRes.projects);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const unsubUpdate = useEventStore.getState().subscribe("project.updated", (e) => {
      setProjects(prev => prev.map(p => p.id === e.project_id ? { ...p, ...e.payload } : p));
      
      const newEvent = {
        time: new Date().toLocaleTimeString([], { hour12: false }),
        text: `Project "${e.payload.name || e.project_id}" updated`,
        type: "Pipeline",
        color: "text-orange-500",
        dot: "bg-orange-500"
      };
      setSystemEvents(prev => [newEvent, ...prev].slice(0, 10));
    });
    
    const unsubCreate = useEventStore.getState().subscribe("project.created", (e) => {
      setProjects(prev => prev.find(p => p.id === e.project_id) ? prev : [{ id: e.project_id, ...e.payload } as Project, ...prev]);
      
      const newEvent = {
        time: new Date().toLocaleTimeString([], { hour12: false }),
        text: `New project "${e.payload.name || e.project_id}" created`,
        type: "Pipeline",
        color: "text-emerald-500",
        dot: "bg-emerald-500"
      };
      setSystemEvents(prev => [newEvent, ...prev].slice(0, 10));
    });
    
    const unsubDelete = useEventStore.getState().subscribe("project.deleted", (e) => {
      setProjects(prev => prev.filter(p => p.id !== e.project_id));
      
      const newEvent = {
        time: new Date().toLocaleTimeString([], { hour12: false }),
        text: `Project "${e.project_id}" deleted`,
        type: "Pipeline",
        color: "text-red-500",
        dot: "bg-red-500"
      };
      setSystemEvents(prev => [newEvent, ...prev].slice(0, 10));
    });
    
    return () => { unsubUpdate(); unsubCreate(); unsubDelete(); };
  }, []);

  const activeCount = projects.filter(p => p.status === "running" || p.status === "retraining").length || 5;

  return (
    <div className="flex flex-col h-full bg-[#0b0c0d] overflow-x-hidden text-white">
      
      {/* HEADER */}
      <div className="px-6 py-4 flex items-center justify-between shrink-0 border-b border-[#222]">
        <div>
          <h1 className="text-lg font-semibold text-white">Control Center</h1>
          <p className="text-[0.7rem] text-white/50 mt-0.5">Real-time overview of your ML orchestration platform</p>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" className="bg-transparent border-[#333] text-white/80 hover:bg-[#111]">
            <UploadCloud className="w-3.5 h-3.5 mr-2" /> Upload Dataset
          </Button>
          <Button size="sm" className="bg-[#f97316] hover:bg-[#ea580c] text-white border-0 shadow-[0_0_15px_rgba(249,115,22,0.3)]">
            <Plus className="w-3.5 h-3.5 mr-2" /> New Project
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        
        {/* STATS ROW (6 items) */}
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
          
          {/* Projects */}
          <Card className="bg-[#111] border-[#222] shadow-sm">
            <CardContent className="p-4 relative overflow-hidden h-full flex flex-col justify-between">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-[0.6rem] font-semibold text-white/50 uppercase tracking-widest">Projects</p>
                  <h3 className="text-2xl font-bold text-white mt-1">12</h3>
                </div>
                <div className="text-orange-500 opacity-80"><Box className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-emerald-500 font-medium z-10 relative">↑ 20% <span className="text-white/30">vs last 30 days</span></div>
              <div className="absolute -bottom-1 left-0 right-0 h-10 opacity-70">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={sparklineDataProjects}>
                    <Line type="monotone" dataKey="value" stroke="#f97316" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Datasets */}
          <Card className="bg-[#111] border-[#222] shadow-sm">
            <CardContent className="p-4 relative overflow-hidden h-full flex flex-col justify-between">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-[0.6rem] font-semibold text-white/50 uppercase tracking-widest">Datasets</p>
                  <h3 className="text-2xl font-bold text-white mt-1">24</h3>
                </div>
                <div className="text-purple-500 opacity-80"><Database className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-emerald-500 font-medium z-10 relative">↑ 14% <span className="text-white/30">vs last 30 days</span></div>
              <div className="absolute -bottom-1 left-0 right-0 h-10 opacity-70">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={sparklineDataDatasets}>
                    <Line type="monotone" dataKey="value" stroke="#a855f7" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Models */}
          <Card className="bg-[#111] border-[#222] shadow-sm">
            <CardContent className="p-4 relative overflow-hidden h-full flex flex-col justify-between">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-[0.6rem] font-semibold text-white/50 uppercase tracking-widest">Models in Registry</p>
                  <h3 className="text-2xl font-bold text-white mt-1">8</h3>
                </div>
                <div className="text-blue-500 opacity-80"><Box className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-emerald-500 font-medium z-10 relative">↑ 33% <span className="text-white/30">vs last 30 days</span></div>
              <div className="absolute -bottom-1 left-0 right-0 h-10 opacity-70">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={sparklineDataModels}>
                    <Line type="monotone" dataKey="value" stroke="#3b82f6" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Pipelines Running */}
          <Card className="bg-[#111] border-[#222] shadow-sm">
            <CardContent className="p-4 relative overflow-hidden h-full flex flex-col justify-between">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-[0.6rem] font-semibold text-white/50 uppercase tracking-widest">Pipelines Running</p>
                  <h3 className="text-2xl font-bold text-white mt-1">{activeCount}</h3>
                </div>
                <div className="text-orange-500 opacity-80"><Play className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-white/50 font-medium z-10 relative">Real-time</div>
              <div className="absolute -bottom-1 left-0 right-0 h-10 opacity-70">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={sparklineDataPipelines}>
                    <Line type="monotone" dataKey="value" stroke="#f97316" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Success Rate */}
          <Card className="bg-[#111] border-[#222] shadow-sm">
            <CardContent className="p-4 relative overflow-hidden h-full flex flex-col justify-between">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-[0.6rem] font-semibold text-white/50 uppercase tracking-widest">Success Rate</p>
                  <h3 className="text-2xl font-bold text-white mt-1">92.4%</h3>
                </div>
                <div className="text-emerald-500 opacity-80"><CheckCircle2 className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-emerald-500 font-medium z-10 relative">↑ 8.6% <span className="text-white/30">vs last 30 days</span></div>
              <div className="absolute -bottom-1 left-0 right-0 h-10 opacity-70">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={sparklineDataSuccess}>
                    <Line type="monotone" dataKey="value" stroke="#10b981" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* System Health */}
          <Card className="bg-[#111] border-[#222] shadow-sm">
            <CardContent className="p-4 relative overflow-hidden h-full flex flex-col justify-between">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-[0.6rem] font-semibold text-white/50 uppercase tracking-widest">System Health</p>
                  <h3 className="text-2xl font-bold text-white mt-1">99.98%</h3>
                </div>
                <div className="text-emerald-500 opacity-80"><Activity className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-white/50 font-medium z-10 relative">Operational</div>
              <div className="absolute -bottom-1 left-0 right-0 h-10 opacity-70">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={sparklineDataHealth}>
                    <Line type="monotone" dataKey="value" stroke="#10b981" strokeWidth={2} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

        </div>

        {/* MIDDLE GRID */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          
          {/* Pipeline Activity Chart */}
          <div className="xl:col-span-4 flex flex-col">
            <Card className="bg-[#111] border-[#222] flex-1">
              <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between">
                <CardTitle className="text-[0.7rem] font-semibold text-white">Pipeline Activity</CardTitle>
                <div className="flex items-center gap-1 bg-[#1a1a1a] border border-[#333] rounded px-2 py-1 text-[0.6rem] text-white/70 cursor-pointer hover:bg-[#222]">
                  Last 7 days <ChevronRight className="w-3 h-3 rotate-90" />
                </div>
              </CardHeader>
              <CardContent className="p-4 pt-0 h-[260px]">
                <div className="flex items-center justify-center gap-6 mb-4 text-[0.6rem]">
                  <div className="flex items-center gap-1.5"><div className="w-2 h-2 rounded-sm bg-[#f97316]"></div><span className="text-white/70">Runs</span></div>
                  <div className="flex items-center gap-1.5"><div className="w-2 h-2 rounded-full bg-[#10b981]"></div><span className="text-white/70">Success Rate</span></div>
                </div>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={pipelineActivityData} margin={{ top: 0, right: 0, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#222" vertical={false} />
                    <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 9, fill: '#666' }} dy={10} />
                    <YAxis yAxisId="left" axisLine={false} tickLine={false} tick={{ fontSize: 9, fill: '#666' }} />
                    <YAxis yAxisId="right" orientation="right" axisLine={false} tickLine={false} tick={{ fontSize: 9, fill: '#666' }} tickFormatter={(val) => `${val}%`} />
                    <Tooltip content={<CustomTooltip />} cursor={{ fill: '#ffffff05' }} />
                    <Bar yAxisId="left" dataKey="runs" fill="#f97316" radius={[2, 2, 0, 0]} maxBarSize={20} />
                    <Line yAxisId="right" type="monotone" dataKey="success" stroke="#10b981" strokeWidth={2} dot={{ r: 3, fill: "#111", stroke: "#10b981", strokeWidth: 2 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          {/* Recent Pipeline Runs */}
          <div className="xl:col-span-4 flex flex-col">
            <Card className="bg-[#111] border-[#222] flex-1">
              <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between border-b border-[#222]">
                <CardTitle className="text-[0.7rem] font-semibold text-white">Recent Pipeline Runs</CardTitle>
                <div className="text-[0.6rem] text-white/50 hover:text-white cursor-pointer transition-colors bg-[#1a1a1a] border border-[#333] rounded px-2 py-1">View all</div>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-[#222]">
                  
                  <div className="p-3.5 flex items-center justify-between hover:bg-[#1a1a1a] transition-colors cursor-pointer">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5"><Activity className="w-4 h-4 text-blue-500" /></div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white/90">Sales Forecasting Pipeline</p>
                        <p className="text-[0.6rem] text-white/50 flex items-center gap-1.5 mt-1">
                          <span className="text-emerald-500">completed</span> • 12m 45s • 2m ago
                        </p>
                      </div>
                    </div>
                    <Badge variant="outline" className="border-emerald-500/20 text-emerald-500 bg-emerald-500/10 font-normal px-2 py-0 h-5 text-[0.6rem]">Completed</Badge>
                  </div>

                  <div className="p-3.5 flex items-center justify-between hover:bg-[#1a1a1a] transition-colors cursor-pointer bg-orange-500/[0.02]">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5"><Play className="w-4 h-4 text-orange-500" /></div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white/90">Fraud Detection Model</p>
                        <p className="text-[0.6rem] text-white/50 flex items-center gap-1.5 mt-1">
                          <span className="text-orange-500">running</span> • Analyst • 18m 22s
                        </p>
                      </div>
                    </div>
                    <Badge variant="outline" className="border-orange-500/20 text-orange-500 bg-orange-500/10 font-normal px-2 py-0 h-5 text-[0.6rem]">Running</Badge>
                  </div>

                  <div className="p-3.5 flex items-center justify-between hover:bg-[#1a1a1a] transition-colors cursor-pointer">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5"><Box className="w-4 h-4 text-emerald-500" /></div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white/90">Customer Churn Prediction</p>
                        <p className="text-[0.6rem] text-white/50 flex items-center gap-1.5 mt-1">
                          <span className="text-emerald-500">completed</span> • 8m 11s • 15m ago
                        </p>
                      </div>
                    </div>
                    <Badge variant="outline" className="border-emerald-500/20 text-emerald-500 bg-emerald-500/10 font-normal px-2 py-0 h-5 text-[0.6rem]">Completed</Badge>
                  </div>

                  <div className="p-3.5 flex items-center justify-between hover:bg-[#1a1a1a] transition-colors cursor-pointer">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5"><Brain className="w-4 h-4 text-red-500" /></div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white/90">Image Classification Training</p>
                        <p className="text-[0.6rem] text-white/50 flex items-center gap-1.5 mt-1">
                          <span className="text-red-500">failed</span> • 22m ago
                        </p>
                      </div>
                    </div>
                    <Badge variant="outline" className="border-red-500/20 text-red-500 bg-red-500/10 font-normal px-2 py-0 h-5 text-[0.6rem]">Failed</Badge>
                  </div>
                  
                  <div className="p-3.5 flex items-center justify-between hover:bg-[#1a1a1a] transition-colors cursor-pointer bg-orange-500/[0.02]">
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5"><FileText className="w-4 h-4 text-orange-500" /></div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white/90">Document Analysis Pipeline</p>
                        <p className="text-[0.6rem] text-white/50 flex items-center gap-1.5 mt-1">
                          <span className="text-orange-500">running</span> • Cleaner • 5m 37s
                        </p>
                      </div>
                    </div>
                    <Badge variant="outline" className="border-orange-500/20 text-orange-500 bg-orange-500/10 font-normal px-2 py-0 h-5 text-[0.6rem]">Running</Badge>
                  </div>

                </div>
              </CardContent>
            </Card>
          </div>

          {/* Active Pipelines Progress */}
          <div className="xl:col-span-4 flex flex-col">
            <Card className="bg-[#111] border-[#222] flex-1">
              <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between border-b border-[#222]">
                <CardTitle className="text-[0.7rem] font-semibold text-white">Active Pipelines</CardTitle>
                <div className="text-[0.6rem] text-white/50 hover:text-white cursor-pointer transition-colors bg-[#1a1a1a] border border-[#333] rounded px-2 py-1">View all</div>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-[#222]">
                  {mockActivePipelines.map((pipeline, i) => (
                    <div key={i} className="p-4 hover:bg-[#1a1a1a] transition-colors cursor-pointer">
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-3">
                          <div className={`w-6 h-6 rounded-full flex items-center justify-center text-[0.55rem] font-bold text-white ${pipeline.color}`}>
                            {pipeline.initials}
                          </div>
                          <div>
                            <p className="text-[0.7rem] font-medium text-white/90">{pipeline.name}</p>
                            <p className="text-[0.6rem] text-white/50">{pipeline.stage}</p>
                          </div>
                        </div>
                        <span className="text-[0.65rem] text-orange-500 font-mono">{pipeline.progress}%</span>
                      </div>
                      <div className="w-full bg-[#222] h-1 rounded-full overflow-hidden mt-2">
                        <div className="bg-orange-500 h-full rounded-full transition-all duration-1000" style={{ width: `${pipeline.progress}%` }}></div>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

        </div>

        {/* BOTTOM GRID */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 pb-6">
          
          {/* Quick Actions */}
          <div className="xl:col-span-4 flex flex-col">
            <Card className="bg-[#111] border-[#222] flex-1">
              <CardHeader className="p-4 pb-2 border-b border-[#222]">
                <CardTitle className="text-[0.7rem] font-semibold text-white">Quick Actions</CardTitle>
              </CardHeader>
              <CardContent className="p-4">
                <div className="grid grid-cols-2 gap-3">
                  
                  <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3">
                    <div className="w-8 h-8 rounded-md bg-orange-500/10 flex items-center justify-center shrink-0 border border-orange-500/20 group-hover:bg-orange-500/20">
                      <Plus className="w-4 h-4 text-orange-500" />
                    </div>
                    <div>
                      <p className="text-[0.7rem] font-medium text-white">New Project</p>
                      <p className="text-[0.55rem] text-white/40 mt-0.5">Create a new project</p>
                    </div>
                  </div>

                  <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3">
                    <div className="w-8 h-8 rounded-md bg-emerald-500/10 flex items-center justify-center shrink-0 border border-emerald-500/20 group-hover:bg-emerald-500/20">
                      <UploadCloud className="w-4 h-4 text-emerald-500" />
                    </div>
                    <div>
                      <p className="text-[0.7rem] font-medium text-white">Upload Dataset</p>
                      <p className="text-[0.55rem] text-white/40 mt-0.5">Import your data</p>
                    </div>
                  </div>

                  <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3">
                    <div className="w-8 h-8 rounded-md bg-emerald-500/10 flex items-center justify-center shrink-0 border border-emerald-500/20 group-hover:bg-emerald-500/20">
                      <Play className="w-4 h-4 text-emerald-500" />
                    </div>
                    <div>
                      <p className="text-[0.7rem] font-medium text-white">Run Pipeline</p>
                      <p className="text-[0.55rem] text-white/40 mt-0.5">Execute ML pipeline</p>
                    </div>
                  </div>

                  <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3">
                    <div className="w-8 h-8 rounded-md bg-purple-500/10 flex items-center justify-center shrink-0 border border-purple-500/20 group-hover:bg-purple-500/20">
                      <Box className="w-4 h-4 text-purple-500" />
                    </div>
                    <div>
                      <p className="text-[0.7rem] font-medium text-white">View Models</p>
                      <p className="text-[0.55rem] text-white/40 mt-0.5">Browse model registry</p>
                    </div>
                  </div>

                  <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3">
                    <div className="w-8 h-8 rounded-md bg-blue-500/10 flex items-center justify-center shrink-0 border border-blue-500/20 group-hover:bg-blue-500/20">
                      <FileText className="w-4 h-4 text-blue-500" />
                    </div>
                    <div>
                      <p className="text-[0.7rem] font-medium text-white">View Reports</p>
                      <p className="text-[0.55rem] text-white/40 mt-0.5">Generate insights</p>
                    </div>
                  </div>

                  <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3">
                    <div className="w-8 h-8 rounded-md bg-orange-500/10 flex items-center justify-center shrink-0 border border-orange-500/20 group-hover:bg-orange-500/20">
                      <MonitorHeart className="w-4 h-4 text-orange-500" />
                    </div>
                    <div>
                      <p className="text-[0.7rem] font-medium text-white">Monitor System</p>
                      <p className="text-[0.55rem] text-white/40 mt-0.5">System health</p>
                    </div>
                  </div>

                </div>
              </CardContent>
            </Card>
          </div>

          {/* System Activity */}
          <div className="xl:col-span-8 flex flex-col">
            <Card className="bg-[#111] border-[#222] flex-1">
              <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between border-b border-[#222]">
                <div>
                  <CardTitle className="text-[0.7rem] font-semibold text-white">System Activity</CardTitle>
                  <CardDescription className="text-[0.6rem] text-white/40 mt-0.5">Live Events</CardDescription>
                </div>
                <div className="text-[0.6rem] text-white/50 hover:text-white cursor-pointer transition-colors bg-[#1a1a1a] border border-[#333] rounded px-2 py-1">View all</div>
              </CardHeader>
              <CardContent className="p-4 h-[220px] overflow-y-auto font-mono text-[0.65rem]">
                <div className="space-y-3">
                  {systemEvents.map((ev, i) => (
                    <div key={i} className="flex items-start gap-4 hover:bg-[#1a1a1a] p-1.5 rounded transition-colors group">
                      <div className="flex items-center gap-2 w-20 shrink-0 opacity-60 group-hover:opacity-100">
                        <div className={`w-1.5 h-1.5 rounded-full ${ev.dot}`}></div>
                        {ev.time}
                      </div>
                      <div className="flex-1 text-white/80 group-hover:text-white">
                        {ev.text}
                      </div>
                      <div className={`w-20 shrink-0 flex items-center justify-end gap-1.5 ${ev.color} opacity-80 group-hover:opacity-100`}>
                        {ev.type === "Pipeline" && <Play className="w-3 h-3" />}
                        {ev.type === "Dataset" && <Database className="w-3 h-3" />}
                        {ev.type === "Model" && <Box className="w-3 h-3" />}
                        {ev.type === "Monitoring" && <Activity className="w-3 h-3" />}
                        {ev.type}
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

        </div>

      </div>
    </div>
  );
}
