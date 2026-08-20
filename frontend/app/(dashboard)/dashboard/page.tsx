"use client";

import { useEffect, useState, useMemo } from "react";
import Link from "next/link";
import { api, Project, Dataset, MLModel, Notification } from "@/lib/api";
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

// Stage progress mapping
const STAGE_PROGRESS: Record<string, number> = {
  "pending": 0,
  "data_ingestion": 15,
  "data_profiling": 30,
  "data_cleaning": 45,
  "feature_engineering": 60,
  "model_training": 75,
  "model_evaluation": 90,
  "completed": 100,
};

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [datasetsTotal, setDatasetsTotal] = useState<number>(0);
  const [modelsTotal, setModelsTotal] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [notifications, setNotifications] = useState<Notification[]>([]);

  useEffect(() => {
    Promise.all([
      api.listProjects(),
      api.listDatasets().catch(() => ({ total: 0 })),
      api.listModels().catch(() => ({ total: 0 })),
      api.listNotifications({ limit: 15 }).catch(() => ({ notifications: [] }))
    ])
      .then(([projRes, dsRes, modRes, notifRes]) => {
        setProjects(projRes.projects || []);
        // @ts-ignore
        setDatasetsTotal(dsRes.total || 0);
        // @ts-ignore
        setModelsTotal(modRes.total || 0);
        // @ts-ignore
        setNotifications(notifRes.notifications || []);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const unsubUpdate = useEventStore.getState().subscribe("project.updated", (e) => {
      setProjects(prev => prev.map(p => p.id === e.project_id ? { ...p, ...e.payload } : p));
      addEvent(`Project "${e.payload.name || e.project_id}" updated`, "Pipeline");
    });
    
    const unsubCreate = useEventStore.getState().subscribe("project.created", (e) => {
      setProjects(prev => prev.find(p => p.id === e.project_id) ? prev : [{ id: e.project_id, ...e.payload } as Project, ...prev]);
      addEvent(`New project "${e.payload.name || e.project_id}" created`, "Pipeline");
    });
    
    const unsubDelete = useEventStore.getState().subscribe("project.deleted", (e) => {
      setProjects(prev => prev.filter(p => p.id !== e.project_id));
      addEvent(`Project "${e.project_id}" deleted`, "Pipeline");
    });
    
    return () => { unsubUpdate(); unsubCreate(); unsubDelete(); };
  }, []);

  const addEvent = (text: string, type: string) => {
    const newNotif = {
      id: Math.random().toString(),
      type: type,
      title: type,
      message: text,
      read: true,
      created_at: new Date().toISOString()
    };
    setNotifications(prev => [newNotif, ...prev].slice(0, 15));
  };

  // Compute derived data
  const activePipelines = projects.filter(p => p.status === "running" || p.status === "retraining" || p.status === "pending");
  const completedCount = projects.filter(p => p.status === "completed").length;
  const failedCount = projects.filter(p => p.status === "failed").length;
  const totalResolved = completedCount + failedCount;
  const successRate = totalResolved > 0 ? (completedCount / totalResolved) * 100 : 0;
  
  // Pipeline Activity Data (Last 7 days)
  const pipelineActivityData = useMemo(() => {
    const data = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date();
      d.setDate(d.getDate() - i);
      const dateStr = d.toISOString().split('T')[0];
      const monthDay = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
      
      const dayProjects = projects.filter(p => p.created_at?.startsWith(dateStr));
      const dayCompleted = dayProjects.filter(p => p.status === "completed").length;
      const dayResolved = dayProjects.filter(p => ["completed", "failed"].includes(p.status)).length;
      const daySuccessRate = dayResolved > 0 ? (dayCompleted / dayResolved) * 100 : (dayProjects.length > 0 ? 100 : 0);
      
      data.push({ name: monthDay, runs: dayProjects.length, success: Math.round(daySuccessRate) });
    }
    return data;
  }, [projects]);

  // Derive sparklines from history (or flat if no history)
  const sparklineDataProjects = pipelineActivityData.map(d => ({ value: d.runs }));
  const sparklineDataSuccess = pipelineActivityData.map(d => ({ value: d.success }));
  const sparklineDataDatasets = [{ value: datasetsTotal }]; // Flat without history
  const sparklineDataModels = [{ value: modelsTotal }];
  const sparklineDataPipelines = [{ value: activePipelines.length }];
  const sparklineDataHealth = [{ value: 100 }]; // 100% operational baseline

  return (
    <div className="flex flex-col h-full bg-[#0b0c0d] overflow-x-hidden text-white">
      
      {/* HEADER */}
      <div className="px-6 py-4 flex items-center justify-between shrink-0 border-b border-[#222]">
        <div>
          <h1 className="text-lg font-semibold text-white">Control Center</h1>
          <p className="text-[0.7rem] text-white/50 mt-0.5">Real-time overview of your ML orchestration platform</p>
        </div>
        <div className="flex items-center gap-3">
          <Link href="/datasets">
            <Button variant="outline" size="sm" className="bg-transparent border-[#333] text-white/80 hover:bg-[#111]">
              <UploadCloud className="w-3.5 h-3.5 mr-2" /> Upload Dataset
            </Button>
          </Link>
          <Link href="/projects/new">
            <Button size="sm" className="bg-[#f97316] hover:bg-[#ea580c] text-white border-0 shadow-none">
              <Plus className="w-3.5 h-3.5 mr-2" /> New Project
            </Button>
          </Link>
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
                  <h3 className="text-2xl font-bold text-white mt-1">{projects.length}</h3>
                </div>
                <div className="text-orange-500 opacity-80"><Box className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-white/40 font-medium z-10 relative">Total projects tracked</div>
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
                  <h3 className="text-2xl font-bold text-white mt-1">{datasetsTotal}</h3>
                </div>
                <div className="text-purple-500 opacity-80"><Database className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-white/40 font-medium z-10 relative">Connected sources</div>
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
                  <h3 className="text-2xl font-bold text-white mt-1">{modelsTotal}</h3>
                </div>
                <div className="text-blue-500 opacity-80"><Brain className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-white/40 font-medium z-10 relative">Trained artifacts</div>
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
                  <h3 className="text-2xl font-bold text-white mt-1">{activePipelines.length}</h3>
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
                  <h3 className="text-2xl font-bold text-white mt-1">{successRate.toFixed(1)}%</h3>
                </div>
                <div className="text-emerald-500 opacity-80"><CheckCircle2 className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-white/40 font-medium z-10 relative">Lifetime accuracy</div>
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
                  <h3 className="text-2xl font-bold text-white mt-1">100%</h3>
                </div>
                <div className="text-emerald-500 opacity-80"><Activity className="w-4 h-4" /></div>
              </div>
              <div className="text-[0.65rem] text-emerald-500 font-medium z-10 relative">Operational</div>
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
                    <YAxis yAxisId="left" axisLine={false} tickLine={false} tick={{ fontSize: 9, fill: '#666' }} allowDecimals={false} />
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
                <Link href="/projects">
                  <div className="text-[0.6rem] text-white/50 hover:text-white cursor-pointer transition-colors bg-[#1a1a1a] border border-[#333] rounded px-2 py-1">View all</div>
                </Link>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-[#222]">
                  {projects.slice(0, 5).map(p => {
                    let color = "text-white/50";
                    let bg = "";
                    let icon = <Activity className="w-4 h-4 text-white/50" />;
                    if (p.status === "completed") { color = "text-emerald-500"; icon = <CheckCircle2 className="w-4 h-4 text-emerald-500" />; }
                    else if (p.status === "running" || p.status === "retraining") { color = "text-orange-500"; bg = "bg-orange-500/[0.02]"; icon = <Play className="w-4 h-4 text-orange-500" />; }
                    else if (p.status === "failed") { color = "text-red-500"; icon = <XCircle className="w-4 h-4 text-red-500" />; }
                    
                    return (
                      <Link href={`/projects/${p.id}`} key={p.id}>
                        <div className={`p-3.5 flex items-center justify-between hover:bg-[#1a1a1a] transition-colors cursor-pointer ${bg}`}>
                          <div className="flex items-start gap-3">
                            <div className="mt-0.5">{icon}</div>
                            <div>
                              <p className="text-[0.7rem] font-medium text-white/90 truncate max-w-[150px]">{p.name}</p>
                              <p className="text-[0.6rem] text-white/50 flex items-center gap-1.5 mt-1">
                                <span className={color}>{p.status}</span> • {p.current_stage ? p.current_stage.replace(/_/g, " ") : "init"}
                              </p>
                            </div>
                          </div>
                          <Badge variant="outline" className={`border-${color.split('-')[1]}-500/20 ${color} bg-${color.split('-')[1]}-500/10 font-normal px-2 py-0 h-5 text-[0.6rem] capitalize`}>
                            {p.status}
                          </Badge>
                        </div>
                      </Link>
                    )
                  })}
                  {projects.length === 0 && (
                    <div className="p-6 text-center text-[0.7rem] text-white/40">No pipeline runs yet.</div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Active Pipelines Progress */}
          <div className="xl:col-span-4 flex flex-col">
            <Card className="bg-[#111] border-[#222] flex-1">
              <CardHeader className="p-4 pb-2 flex flex-row items-center justify-between border-b border-[#222]">
                <CardTitle className="text-[0.7rem] font-semibold text-white">Active Pipelines</CardTitle>
                <Link href="/projects">
                  <div className="text-[0.6rem] text-white/50 hover:text-white cursor-pointer transition-colors bg-[#1a1a1a] border border-[#333] rounded px-2 py-1">View all</div>
                </Link>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-[#222]">
                  {activePipelines.slice(0, 5).map((pipeline, i) => {
                    const progress = STAGE_PROGRESS[pipeline.current_stage || "pending"] || 10;
                    return (
                      <Link href={`/projects/${pipeline.id}`} key={pipeline.id}>
                        <div className="p-4 hover:bg-[#1a1a1a] transition-colors cursor-pointer">
                          <div className="flex items-center justify-between mb-2">
                            <div className="flex items-center gap-3">
                              <div className={`w-6 h-6 rounded-full flex items-center justify-center text-[0.55rem] font-bold text-white bg-orange-500`}>
                                {pipeline.name.substring(0, 2).toUpperCase()}
                              </div>
                              <div>
                                <p className="text-[0.7rem] font-medium text-white/90 truncate max-w-[130px]">{pipeline.name}</p>
                                <p className="text-[0.6rem] text-white/50 capitalize">{pipeline.current_stage?.replace(/_/g, " ") || "Initializing"}</p>
                              </div>
                            </div>
                            <span className="text-[0.65rem] text-orange-500 font-mono">{progress}%</span>
                          </div>
                          <div className="w-full bg-[#222] h-1 rounded-full overflow-hidden mt-2">
                            <div className="bg-orange-500 h-full rounded-full transition-all duration-1000" style={{ width: `${progress}%` }}></div>
                          </div>
                        </div>
                      </Link>
                    )
                  })}
                  {activePipelines.length === 0 && (
                    <div className="p-6 text-center text-[0.7rem] text-white/40">No active pipelines running.</div>
                  )}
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
                <div className="grid grid-cols-2 gap-3 h-full">
                  
                  <Link href="/projects/new">
                    <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3 h-full">
                      <div className="w-8 h-8 rounded-md bg-orange-500/10 flex items-center justify-center shrink-0 border border-orange-500/20 group-hover:bg-orange-500/20">
                        <Plus className="w-4 h-4 text-orange-500" />
                      </div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white">New Project</p>
                        <p className="text-[0.55rem] text-white/40 mt-0.5">Create a new project</p>
                      </div>
                    </div>
                  </Link>

                  <Link href="/datasets">
                    <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3 h-full">
                      <div className="w-8 h-8 rounded-md bg-emerald-500/10 flex items-center justify-center shrink-0 border border-emerald-500/20 group-hover:bg-emerald-500/20">
                        <UploadCloud className="w-4 h-4 text-emerald-500" />
                      </div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white">Upload Dataset</p>
                        <p className="text-[0.55rem] text-white/40 mt-0.5">Import your data</p>
                      </div>
                    </div>
                  </Link>

                  <Link href="/projects">
                    <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3 h-full">
                      <div className="w-8 h-8 rounded-md bg-blue-500/10 flex items-center justify-center shrink-0 border border-blue-500/20 group-hover:bg-blue-500/20">
                        <Play className="w-4 h-4 text-blue-500" />
                      </div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white">Run Pipeline</p>
                        <p className="text-[0.55rem] text-white/40 mt-0.5">Execute ML pipeline</p>
                      </div>
                    </div>
                  </Link>

                  <Link href="/models">
                    <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3 h-full">
                      <div className="w-8 h-8 rounded-md bg-purple-500/10 flex items-center justify-center shrink-0 border border-purple-500/20 group-hover:bg-purple-500/20">
                        <Box className="w-4 h-4 text-purple-500" />
                      </div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white">View Models</p>
                        <p className="text-[0.55rem] text-white/40 mt-0.5">Browse model registry</p>
                      </div>
                    </div>
                  </Link>

                  <Link href="/reports">
                    <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3 h-full">
                      <div className="w-8 h-8 rounded-md bg-cyan-500/10 flex items-center justify-center shrink-0 border border-cyan-500/20 group-hover:bg-cyan-500/20">
                        <FileText className="w-4 h-4 text-cyan-500" />
                      </div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white">View Reports</p>
                        <p className="text-[0.55rem] text-white/40 mt-0.5">Generate insights</p>
                      </div>
                    </div>
                  </Link>

                  <Link href="/monitoring">
                    <div className="border border-[#222] bg-[#151515] rounded-lg p-3 hover:bg-[#1a1a1a] transition-colors cursor-pointer group flex items-start gap-3 h-full">
                      <div className="w-8 h-8 rounded-md bg-rose-500/10 flex items-center justify-center shrink-0 border border-rose-500/20 group-hover:bg-rose-500/20">
                        <Activity className="w-4 h-4 text-rose-500" />
                      </div>
                      <div>
                        <p className="text-[0.7rem] font-medium text-white">Monitor System</p>
                        <p className="text-[0.55rem] text-white/40 mt-0.5">System health</p>
                      </div>
                    </div>
                  </Link>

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
                  {notifications.slice(0, 15).map((ev) => {
                    const time = new Date(ev.created_at).toLocaleTimeString([], { hour12: false });
                    let dotColor = "bg-orange-500";
                    let textColor = "text-orange-500";
                    if (ev.message?.toLowerCase().includes("completed") || ev.message?.toLowerCase().includes("success")) {
                      dotColor = "bg-emerald-500"; textColor = "text-emerald-500";
                    } else if (ev.message?.toLowerCase().includes("failed") || ev.message?.toLowerCase().includes("error")) {
                      dotColor = "bg-red-500"; textColor = "text-red-500";
                    }
                    
                    return (
                      <div key={ev.id} className="flex items-start gap-4 hover:bg-[#1a1a1a] p-1.5 rounded transition-colors group">
                        <div className="flex items-center gap-2 w-20 shrink-0 opacity-60 group-hover:opacity-100">
                          <div className={`w-1.5 h-1.5 rounded-full ${dotColor}`}></div>
                          {time}
                        </div>
                        <div className="flex-1 text-white/80 group-hover:text-white">
                          {ev.message}
                        </div>
                        <div className={`w-20 shrink-0 flex items-center justify-end gap-1.5 ${textColor} opacity-80 group-hover:opacity-100 capitalize`}>
                          <Activity className="w-3 h-3" />
                          {ev.type || "System"}
                        </div>
                      </div>
                    );
                  })}
                  {notifications.length === 0 && (
                    <div className="text-white/40 text-center py-6">No recent system activity.</div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>

        </div>

      </div>
    </div>
  );
}
