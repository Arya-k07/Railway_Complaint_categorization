import React, { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useTheme } from "../contexts/ThemeContext";
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
} from "recharts";
import { formatDate } from "../utils/helpers";
import apiService from "../services/apiService";

const SEVERITY_COLORS = {
  High:   { bg: "bg-red-100 dark:bg-red-900/30",    text: "text-red-700 dark:text-red-300",    dot: "#ef4444" },
  Medium: { bg: "bg-yellow-100 dark:bg-yellow-900/30", text: "text-yellow-700 dark:text-yellow-300", dot: "#f59e0b" },
  Low:    { bg: "bg-green-100 dark:bg-green-900/30", text: "text-green-700 dark:text-green-300", dot: "#10b981" },
};

const CATEGORY_COLORS = {
  "Delay Issues":    "#3b82f6",
  "Service Delay":   "#3b82f6",
  "Cleanliness":     "#10b981",
  "Staff Behavior":  "#8b5cf6",
  "Safety":          "#ef4444",
  "Facilities":      "#06b6d4",
  "Food":            "#f59e0b",
};

const Badge = ({ children, variant = "default", isDark }) => {
  const styles = {
    default: isDark ? "bg-gray-700 text-gray-200"           : "bg-gray-100 text-gray-700",
    blue:    isDark ? "bg-blue-900/40 text-blue-300"         : "bg-blue-100 text-blue-700",
    red:     isDark ? "bg-red-900/40 text-red-300"           : "bg-red-100 text-red-700",
    yellow:  isDark ? "bg-yellow-900/40 text-yellow-300"     : "bg-yellow-100 text-yellow-700",
    green:   isDark ? "bg-green-900/40 text-green-300"       : "bg-green-100 text-green-700",
    purple:  isDark ? "bg-purple-900/40 text-purple-300"     : "bg-purple-100 text-purple-700",
  };
  return (
    <span className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold font-mono ${styles[variant]}`}>
      {children}
    </span>
  );
};

const InfoCard = ({ label, value, accent, isDark }) => (
  <div className={`rounded-xl p-4 border shadow-sm ${isDark ? "bg-gray-800 border-gray-700" : "bg-white border-gray-200"}`}>
    <div className={`text-[10px] uppercase tracking-widest font-mono mb-1 ${isDark ? "text-gray-400" : "text-gray-500"}`}>{label}</div>
    <div className={`text-xl font-black font-mono truncate ${accent || (isDark ? "text-white" : "text-gray-900")}`}>{value}</div>
  </div>
);

const OutputPage = () => {
  const { complaintId } = useParams();
  const { isDark } = useTheme();
  const navigate = useNavigate();
  const [complaint, setComplaint] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const loadComplaint = async () => {
      const stored = localStorage.getItem(`complaint_${complaintId}`);
      if (stored) {
        setComplaint(JSON.parse(stored));
        setLoading(false);
        return;
      }
      try {
        const data = await apiService.getComplaint(complaintId);
        if (data && data.id) {
          setComplaint(data);
          localStorage.setItem(`complaint_${complaintId}`, JSON.stringify(data));
        } else {
          setError("Complaint not found.");
        }
      } catch {
        setError("Failed to load complaint.");
      }
      setLoading(false);
    };
    loadComplaint();
  }, [complaintId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-spin rounded-full h-16 w-16 border-4 border-blue-500 border-t-transparent" />
          <p className={`text-sm font-mono ${isDark ? "text-gray-400" : "text-gray-500"}`}>Loading analysis…</p>
        </div>
      </div>
    );
  }

  if (!complaint || error) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className={`text-center ${isDark ? "text-white" : "text-gray-900"}`}>
          <div className="text-5xl mb-4">🔍</div>
          <h2 className="text-2xl font-bold mb-2">Complaint Not Found</h2>
          <p className={`mb-6 text-sm ${isDark ? "text-gray-400" : "text-gray-600"}`}>{error || "The complaint you're looking for doesn't exist."}</p>
          <button onClick={() => navigate("/app/complaints")} className="px-6 py-2 rounded-lg font-medium bg-blue-600 hover:bg-blue-700 text-white transition-colors">
            ← Back to Complaints
          </button>
        </div>
      </div>
    );
  }

  const category = complaint.final_category || complaint.category || "Unknown";
  const severity = complaint.severity || "Medium";
  const priority = complaint.priority_flag || "Normal";
  const confCat  = complaint.confidence_category || complaint.confidence || 0.85;
  const confSev  = complaint.confidence_severity || 0.75;
  const sevMeta  = SEVERITY_COLORS[severity] || SEVERITY_COLORS.Medium;
  const catColor = CATEGORY_COLORS[category] || "#3b82f6";

  const confData = [
    { name: category, value: parseFloat((confCat * 100).toFixed(1)) },
    { name: "Other",  value: parseFloat(((1 - confCat) * 100).toFixed(1)) },
  ];
  const sevData = [
    { name: severity, value: parseFloat((confSev * 100).toFixed(1)) },
    { name: "Other",  value: parseFloat(((1 - confSev) * 100).toFixed(1)) },
  ];

  const similar = Object.keys(localStorage)
    .filter(k => k.startsWith("complaint_") && k !== `complaint_${complaintId}`)
    .map(k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } })
    .filter(c => c && (c.final_category === category || c.category === category))
    .slice(0, 3);

  const card = `rounded-xl p-5 border shadow-sm ${isDark ? "bg-gray-800 border-gray-700" : "bg-white border-gray-200"}`;
  const h2   = `text-lg font-bold mb-4 ${isDark ? "text-white" : "text-gray-900"}`;
  const sub  = `text-[10px] font-mono uppercase tracking-widest ${isDark ? "text-gray-400" : "text-gray-500"}`;

  return (
    <div className="space-y-6 w-full pb-12">

      {/* Back */}
      <button
        onClick={() => navigate("/app/complaints")}
        className={`flex items-center gap-2 text-sm font-medium transition-colors ${isDark ? "text-gray-400 hover:text-white" : "text-gray-500 hover:text-gray-900"}`}
      >
        ← Back to Complaints
      </button>

      {/* Header card — complaint text + badges */}
      <div className={card}>
        <div className="flex items-start justify-between flex-wrap gap-3 mb-4">
          <div>
            <div className={sub}>Complaint ID</div>
            <h1 className={`text-xl font-black font-mono mt-1 ${isDark ? "text-white" : "text-gray-900"}`}>#{complaint.id}</h1>
          </div>
          <div className={`text-xs font-mono ${isDark ? "text-gray-400" : "text-gray-500"}`}>
            {formatDate(complaint.timestamp || complaint.date)}
          </div>
        </div>

        {/* Complaint text */}
        <div className={`rounded-lg p-4 mb-5 ${isDark ? "bg-gray-900/60 border border-gray-700" : "bg-gray-50 border border-gray-200"}`}>
          <div className={`${sub} mb-2`}>Original Complaint</div>
          <p className={`text-sm leading-relaxed ${isDark ? "text-gray-200" : "text-gray-800"}`}>{complaint.text}</p>
          {complaint.location && (
            <div className={`mt-2 text-xs font-mono ${isDark ? "text-gray-500" : "text-gray-400"}`}>
              📍 {complaint.location}{complaint.zone ? ` · ${complaint.zone} Railway Zone` : ""}
            </div>
          )}
        </div>

        {/* Category + Severity + Priority */}
        <div className="flex flex-wrap gap-4 items-end">
          <div>
            <div className={`${sub} mb-1`}>Category / Label</div>
            <span className="inline-flex items-center gap-2 px-4 py-2 rounded-full text-sm font-bold text-white" style={{ backgroundColor: catColor }}>
              🏷 {category}
            </span>
          </div>
          <div>
            <div className={`${sub} mb-1`}>Severity</div>
            <span className={`inline-flex items-center gap-2 px-4 py-2 rounded-full text-sm font-bold ${sevMeta.bg} ${sevMeta.text}`}>
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: sevMeta.dot }} />
              {severity}
            </span>
          </div>
          <div>
            <div className={`${sub} mb-1`}>Priority</div>
            <Badge variant={priority === "HIGH" || priority === "URGENT" ? "red" : priority === "MEDIUM" ? "yellow" : "green"} isDark={isDark}>
              {priority}
            </Badge>
          </div>
          {complaint.trainNo && (
            <div>
              <div className={`${sub} mb-1`}>Train No.</div>
              <Badge variant="blue" isDark={isDark}>{complaint.trainNo}</Badge>
            </div>
          )}
        </div>
      </div>

      {/* Confidence score tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <InfoCard label="Category Confidence" value={`${(confCat * 100).toFixed(1)}%`} accent="text-blue-500" isDark={isDark} />
        <InfoCard label="Severity Confidence" value={`${(confSev * 100).toFixed(1)}%`} accent={sevMeta.text} isDark={isDark} />
        <InfoCard label="Detected Category"   value={category}  isDark={isDark} />
        <InfoCard label="Detected Severity"   value={severity}  isDark={isDark} />
      </div>

      {/* Pie charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className={card}>
          <div className={h2}>Category Confidence</div>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie data={confData} cx="50%" cy="50%" innerRadius={50} outerRadius={80} dataKey="value" paddingAngle={3} strokeWidth={0}>
                <Cell fill={catColor} />
                <Cell fill={isDark ? "#374151" : "#e5e7eb"} />
              </Pie>
              <Tooltip formatter={(v) => `${v}%`} contentStyle={{ background: isDark ? "#1f2937" : "#fff", border: "none", borderRadius: 8 }} />
            </PieChart>
          </ResponsiveContainer>
          <div className="flex justify-center gap-3 mt-1">
            <div className="flex items-center gap-2">
              <div className="w-3 h-3 rounded-full" style={{ backgroundColor: catColor }} />
              <span className={`text-xs font-mono ${isDark ? "text-gray-300" : "text-gray-600"}`}>{category} — {(confCat * 100).toFixed(1)}%</span>
            </div>
          </div>
        </div>

        <div className={card}>
          <div className={h2}>Severity Confidence</div>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie data={sevData} cx="50%" cy="50%" innerRadius={50} outerRadius={80} dataKey="value" paddingAngle={3} strokeWidth={0}>
                <Cell fill={sevMeta.dot} />
                <Cell fill={isDark ? "#374151" : "#e5e7eb"} />
              </Pie>
              <Tooltip formatter={(v) => `${v}%`} contentStyle={{ background: isDark ? "#1f2937" : "#fff", border: "none", borderRadius: 8 }} />
            </PieChart>
          </ResponsiveContainer>
          <div className="flex justify-center gap-3 mt-1">
            <div className="flex items-center gap-2">
              <div className="w-3 h-3 rounded-full" style={{ backgroundColor: sevMeta.dot }} />
              <span className={`text-xs font-mono ${isDark ? "text-gray-300" : "text-gray-600"}`}>{severity} — {(confSev * 100).toFixed(1)}%</span>
            </div>
          </div>
        </div>
      </div>

      {/* Full AI Analysis fields */}
      {complaint.aiAnalysis && (
        <div className={card}>
          <div className={h2}>AI Analysis Output</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {Object.entries(complaint.aiAnalysis)
              .filter(([k]) => !["text", "id"].includes(k))
              .map(([k, v]) => (
                <div key={k} className={`rounded-lg p-3 ${isDark ? "bg-gray-900/50 border border-gray-700" : "bg-gray-50 border border-gray-200"}`}>
                  <div className={`${sub} mb-1`}>{k.replace(/_/g, " ")}</div>
                  <div className={`text-sm font-mono font-semibold ${isDark ? "text-gray-200" : "text-gray-800"}`}>
                    {Array.isArray(v) ? v.join(", ") : typeof v === "number" ? v.toFixed(4) : String(v)}
                  </div>
                </div>
              ))}
          </div>
        </div>
      )}

      {/* Similar Complaints */}
      <div className={card}>
        <div className={h2}>Similar Complaints — {category}</div>
        {similar.length === 0 ? (
          <p className={`text-sm font-mono text-center py-6 ${isDark ? "text-gray-500" : "text-gray-400"}`}>
            No similar complaints in cache yet.
          </p>
        ) : (
          <div className="space-y-3">
            {similar.map((s) => (
              <div key={s.id} className={`rounded-lg p-4 border ${isDark ? "bg-gray-900/40 border-gray-700" : "bg-gray-50 border-gray-200"}`}>
                <div className="flex items-center gap-2 mb-2 flex-wrap">
                  <span className={`font-mono text-[10px] px-2 py-0.5 rounded ${isDark ? "bg-gray-700 text-gray-300" : "bg-gray-200 text-gray-600"}`}>#{s.id}</span>
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${(SEVERITY_COLORS[s.severity] || SEVERITY_COLORS.Medium).bg} ${(SEVERITY_COLORS[s.severity] || SEVERITY_COLORS.Medium).text}`}>{s.severity}</span>
                  <span className={`text-[10px] font-mono ml-auto ${isDark ? "text-gray-500" : "text-gray-400"}`}>{formatDate(s.timestamp || s.date)}</span>
                </div>
                <p className={`text-xs leading-relaxed line-clamp-2 ${isDark ? "text-gray-300" : "text-gray-700"}`}>{s.text}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Actions */}
      <div className={card}>
        <div className={h2}>Recommended Actions</div>
        <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-3 gap-3">
          <button className="py-3 px-4 rounded-lg font-semibold text-sm bg-blue-600 hover:bg-blue-700 text-white transition-colors">
            🚨 Escalate to Department
          </button>
          <button className={`py-3 px-4 rounded-lg font-semibold text-sm border transition-colors ${isDark ? "border-gray-600 text-gray-300 hover:bg-gray-700" : "border-gray-300 text-gray-700 hover:bg-gray-50"}`}>
            📄 Add to Report
          </button>
          <button className={`py-3 px-4 rounded-lg font-semibold text-sm border transition-colors ${isDark ? "border-gray-600 text-gray-300 hover:bg-gray-700" : "border-gray-300 text-gray-700 hover:bg-gray-50"}`}>
            ✅ Mark as Resolved
          </button>
        </div>
      </div>

    </div>
  );
};

export default OutputPage;
