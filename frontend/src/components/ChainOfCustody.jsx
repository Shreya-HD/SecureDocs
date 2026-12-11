
import { useEffect, useState } from "react";

import {
  ShieldCheck,
  RefreshCw,
  Search,
  FileText,
  Clock3,
  User,
  Fingerprint,
  Activity,
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  Lock,
  History,
} from "lucide-react";

import api from "../api";


function formatDate(value) {
  if (!value) return "—";

  return new Date(value).toLocaleString();
}


function formatFileSize(bytes) {
  if (!bytes) return "0 Bytes";

  const units = ["Bytes", "KB", "MB", "GB"];
  const index = Math.floor(Math.log(bytes) / Math.log(1024));

  return (
    (bytes / Math.pow(1024, index)).toFixed(2) +
    " " +
    units[index]
  );
}


const ACTION_STYLES = {
  EVIDENCE_UPLOADED: {
    color: "bg-[#e1f2ef] text-[#087e83]",
    icon: FileText,
  },
  INTEGRITY_VERIFIED: {
    color: "bg-[#e1f2ef] text-[#087e83]",
    icon: ShieldCheck,
  },
  EVIDENCE_VIEWED: {
    color: "bg-[#e9eef5] text-[#14243a]",
    icon: Eye,
  },
  EVIDENCE_DOWNLOADED: {
    color: "bg-[#f8f0dc] text-[#8b6824]",
    icon: Download,
  },
  INTEGRITY_FAILED: {
    color: "bg-[#f3e7e9] text-[#773b45]",
    icon: AlertCircle,
  },
  FILE_MISSING: {
    color: "bg-[#f3e7e9] text-[#773b45]",
    icon: AlertCircle,
  },
};


function ChainOfCustody() {
  const [evidence, setEvidence] = useState([]);
  const [selectedEvidence, setSelectedEvidence] = useState("");
  const [custodyData, setCustodyData] = useState(null);

  const [loading, setLoading] = useState(true);
  const [timelineLoading, setTimelineLoading] = useState(false);

  const [searchTerm, setSearchTerm] = useState("");
  const [error, setError] = useState("");

  // ---------------------------------------
  // LOAD ACCESSIBLE EVIDENCE
  // ---------------------------------------

  async function loadEvidence() {
    setLoading(true);
    setError("");

    try {
      const response = await api.get("/evidence/");

      const records = Array.isArray(response.data?.evidence)
        ? response.data.evidence
        : [];

      setEvidence(records);

      if (records.length > 0) {
        setSelectedEvidence((previous) => {
          if (previous && records.some(
            (item) => item.evidence_id === previous
          )) {
            return previous;
          }

          return records[0].evidence_id;
        });
      } else {
        setSelectedEvidence("");
        setCustodyData(null);
      }
    } catch (err) {
      console.error("Evidence loading error:", err);

      setError(
        err.response?.data?.detail ||
        "Unable to load accessible evidence records."
      );
    } finally {
      setLoading(false);
    }
  }


  useEffect(() => {
    loadEvidence();
  }, []);


  // ---------------------------------------
  // LOAD SELECTED EVIDENCE HISTORY
  // ---------------------------------------

  async function loadTimeline(evidenceId) {
    if (!evidenceId) {
      setCustodyData(null);
      return;
    }

    setTimelineLoading(true);
    setError("");

    try {
      const response = await api.get(
        `/chain-of-custody/${encodeURIComponent(evidenceId)}`
      );

      setCustodyData(response.data);
    } catch (err) {
      console.error("Chain of custody loading error:", err);

      setCustodyData(null);

      setError(
        err.response?.data?.detail ||
        "Unable to load the evidence activity history."
      );
    } finally {
      setTimelineLoading(false);
    }
  }


  useEffect(() => {
    if (selectedEvidence) {
      loadTimeline(selectedEvidence);
    }
  }, [selectedEvidence]);


  // ---------------------------------------
  // SEARCH
  // ---------------------------------------

  const filteredEvidence = evidence.filter((item) => {
    const search = searchTerm.toLowerCase();

    return (
      (item.original_filename || "").toLowerCase().includes(search) ||
      (item.case_id || "").toLowerCase().includes(search) ||
      (item.evidence_id || "").toLowerCase().includes(search)
    );
  });


  const events = custodyData?.events || [];
  const evidenceDetails = custodyData?.evidence;


  // ---------------------------------------
  // PAGE UI
  // ---------------------------------------

  return (
    <div className="space-y-7">

      {/* HEADER */}

      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">

        <div>

          <div className="flex items-center gap-2 mb-2">

            <ShieldCheck size={17} className="text-[#087e83]" />

            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Evidence Accountability
            </span>

          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            Chain of Custody
          </h2>

          <p className="text-[#64748b] mt-1">
            Review the recorded history of digital evidence activities.
          </p>

        </div>


        <button
          onClick={() => {
            loadEvidence();

            if (selectedEvidence) {
              loadTimeline(selectedEvidence);
            }
          }}
          disabled={loading || timelineLoading}
          className="flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-[#dcd8cd] bg-white text-[#14243a] hover:bg-[#f7f6f2] text-sm font-semibold transition disabled:opacity-50"
        >

          <RefreshCw
            size={17}
            className={loading || timelineLoading ? "animate-spin" : ""}
          />

          Refresh History

        </button>

      </div>


      {/* ERROR */}

      {error && (

        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f3e7e9] border border-[#e7cdd2] text-[#773b45]">

          <AlertCircle size={19} className="shrink-0 mt-0.5" />

          <p className="text-sm font-medium">{error}</p>

        </div>

      )}


      {/* SUMMARY */}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">

        <SummaryCard
          title="Accessible Evidence"
          value={evidence.length}
          icon={FileText}
          color="navy"
        />

        <SummaryCard
          title="Recorded Events"
          value={events.length}
          icon={Activity}
          color="teal"
        />

        <SummaryCard
          title="Selected Evidence"
          value={evidenceDetails ? "Active" : "—"}
          icon={Fingerprint}
          color="gold"
        />

      </div>


      {/* EVIDENCE SELECTOR */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="flex items-center gap-3 mb-5">

          <div className="p-3 bg-[#e1f2ef] rounded-xl">

            <Search size={21} className="text-[#087e83]" />

          </div>

          <div>

            <h3 className="text-lg font-bold text-[#14243a]">
              Select Evidence Record
            </h3>

            <p className="text-sm text-[#84909f] mt-1">
              Choose an evidence file to inspect its recorded history.
            </p>

          </div>

        </div>


        <input
          type="text"
          value={searchTerm}
          onChange={(event) => setSearchTerm(event.target.value)}
          placeholder="Search by filename, case ID or evidence ID..."
          className="w-full border border-[#e5e1d8] bg-[#faf9f6] rounded-xl px-4 py-3 mb-4 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
        />


        {loading ? (

          <div className="text-center py-8 text-[#64748b]">
            <RefreshCw size={23} className="animate-spin mx-auto mb-3 text-[#087e83]" />
            <p className="text-sm">Loading evidence records...</p>
          </div>

        ) : filteredEvidence.length === 0 ? (

          <div className="text-center py-8 text-[#84909f]">
            <FileText size={32} className="mx-auto mb-3" />
            <p className="text-sm font-medium">
              No accessible evidence records found.
            </p>
          </div>

        ) : (

          <div className="space-y-2">

            {filteredEvidence.map((item) => (

              <button
                key={item.evidence_id}
                type="button"
                onClick={() => setSelectedEvidence(item.evidence_id)}
                className={`w-full flex items-center justify-between gap-4 p-4 rounded-xl border text-left transition ${
                  selectedEvidence === item.evidence_id
                    ? "border-[#087e83] bg-[#eaf5f3]"
                    : "border-[#e5e1d8] bg-[#faf9f6] hover:bg-[#f1f4f5]"
                }`}
              >

                <div className="flex items-center gap-3 min-w-0">

                  <div className="p-2.5 bg-white rounded-lg shrink-0">
                    <FileText size={19} className="text-[#087e83]" />
                  </div>

                  <div className="min-w-0">

                    <p className="text-sm font-semibold text-[#14243a] truncate">
                      {item.original_filename}
                    </p>

                    <p className="text-xs text-[#84909f] mt-1 break-all">
                      {item.evidence_id}
                    </p>

                  </div>

                </div>


                <div className="text-right shrink-0">

                  <p className="text-xs font-semibold text-[#64748b]">
                    {item.case_id}
                  </p>

                  <p className="text-xs text-[#84909f] mt-1">
                    {formatFileSize(item.file_size)}
                  </p>

                </div>

              </button>

            ))}

          </div>

        )}

      </div>


      {/* SELECTED EVIDENCE DETAILS */}

      {evidenceDetails && (

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

          <div className="flex items-center gap-3 mb-6">

            <div className="p-3 bg-[#e1f2ef] rounded-xl">
              <Fingerprint size={22} className="text-[#087e83]" />
            </div>

            <div>
              <h3 className="text-lg font-bold text-[#14243a]">
                Evidence Information
              </h3>

              <p className="text-sm text-[#84909f] mt-1">
                Original evidence record and integrity reference.
              </p>
            </div>

          </div>


          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">

            <InfoItem
              label="Original Filename"
              value={evidenceDetails.original_filename}
            />

            <InfoItem
              label="Evidence ID"
              value={evidenceDetails.evidence_id}
            />

            <InfoItem
              label="Case ID"
              value={evidenceDetails.case_id}
            />

            <InfoItem
              label="Uploaded By"
              value={evidenceDetails.uploaded_by}
            />

            <InfoItem
              label="Uploaded At"
              value={formatDate(evidenceDetails.uploaded_at)}
            />

            <InfoItem
              label="Evidence Status"
              value={evidenceDetails.status}
            />

            <InfoItem
              label="File Type"
              value={evidenceDetails.file_type}
            />

            <InfoItem
              label="File Size"
              value={formatFileSize(evidenceDetails.file_size)}
            />

          </div>


          <div className="mt-5 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]">

            <div className="flex items-center gap-2 text-[#8b6824] mb-2">

              <Lock size={17} />

              <span className="text-sm font-semibold">
                SHA-256 Integrity Hash
              </span>

            </div>

            <p className="text-xs text-[#786b50] break-all font-mono leading-relaxed">
              {evidenceDetails.sha256_hash}
            </p>

          </div>

        </div>

      )}


      {/* TIMELINE */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="flex items-center gap-3 mb-6">

          <div className="p-3 bg-[#e1f2ef] rounded-xl">
            <History size={22} className="text-[#087e83]" />
          </div>

          <div>

            <h3 className="text-lg font-bold text-[#14243a]">
              Evidence Activity Timeline
            </h3>

            <p className="text-sm text-[#84909f] mt-1">
              Chronological record of available evidence events.
            </p>

          </div>

        </div>


        {timelineLoading ? (

          <div className="text-center py-12 text-[#64748b]">

            <RefreshCw size={25} className="animate-spin mx-auto mb-3 text-[#087e83]" />

            <p className="text-sm">Loading activity history...</p>

          </div>

        ) : !selectedEvidence ? (

          <div className="text-center py-12 text-[#84909f]">
            Select an evidence record to view its history.
          </div>

        ) : events.length === 0 ? (

          <div className="text-center py-12 text-[#84909f]">

            <Clock3 size={34} className="mx-auto mb-3" />

            <p className="text-sm font-semibold text-[#14243a]">
              No recorded activity found
            </p>

            <p className="text-xs mt-2">
              No activity events are currently available for this evidence.
            </p>

          </div>

        ) : (

          <div className="relative ml-3">

            <div className="absolute left-[15px] top-3 bottom-3 w-px bg-[#d9e5e3]" />


            <div className="space-y-7">

              {events.map((event, index) => {

                const style = ACTION_STYLES[event.action] || {
                  color: "bg-[#e9eef5] text-[#14243a]",
                  icon: Activity,
                };

                const EventIcon = style.icon;

                return (

                  <div
                    key={`${event.event_id}-${index}`}
                    className="relative flex gap-4"
                  >

                    <div className={`relative z-10 w-8 h-8 rounded-full flex items-center justify-center shrink-0 border-4 border-white ${style.color}`}>

                      <EventIcon size={15} />

                    </div>


                    <div className="flex-1 min-w-0 pb-2">

                      <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-2">

                        <div>

                          <h4 className="text-sm font-bold text-[#14243a]">
                            {event.description}
                          </h4>

                          <p className="text-xs text-[#84909f] mt-1">
                            {event.action}
                          </p>

                        </div>

                        <span className="inline-flex items-center gap-1.5 text-xs text-[#64748b] shrink-0">

                          <Clock3 size={13} />

                          {formatDate(event.created_at)}

                        </span>

                      </div>


                      <div className="mt-3 p-4 bg-[#faf9f6] border border-[#eeeae2] rounded-xl space-y-3">

                        <div className="flex items-start gap-2">

                          <User size={15} className="text-[#087e83] mt-0.5 shrink-0" />

                          <div className="min-w-0">

                            <p className="text-xs text-[#84909f]">
                              Recorded Actor
                            </p>

                            <p className="text-sm font-medium text-[#14243a] break-all">
                              {event.actor_email || "Not recorded"}
                            </p>

                          </div>

                        </div>


                        {event.details && (

                          <div>

                            <p className="text-xs text-[#84909f] mb-1">
                              Event Details
                            </p>

                            <p className="text-sm text-[#475569] break-words">
                              {event.details}
                            </p>

                          </div>

                        )}


                        {event.ip_address && (

                          <div>

                            <p className="text-xs text-[#84909f]">
                              IP Address
                            </p>

                            <p className="text-xs font-mono text-[#475569] mt-1">
                              {event.ip_address}
                            </p>

                          </div>

                        )}


                        <div className="flex items-center justify-between gap-3 pt-2 border-t border-[#e5e1d8]">

                          <span className="text-xs text-[#84909f]">
                            Record source
                          </span>

                          <span className="text-xs font-semibold text-[#087e83]">
                            {event.source === "evidence_record"
                              ? "Evidence Record"
                              : "Audit Log"}
                          </span>

                        </div>

                      </div>

                    </div>

                  </div>

                );
              })}

            </div>

          </div>

        )}

      </div>


      {/* INFORMATION NOTE */}

      <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]">

        <ShieldCheck size={19} className="text-[#8b6824] shrink-0 mt-0.5" />

        <div>

          <p className="text-sm font-semibold text-[#8b6824]">
            Historical Record Notice
          </p>

          <p className="text-xs text-[#786b50] mt-1 leading-relaxed">
            This timeline displays available digital evidence upload and audit events. It does not represent physical evidence handovers or custody transfers unless those events are separately recorded by the system.
          </p>

        </div>

      </div>

    </div>
  );
}


// ---------------------------------------
// INFORMATION ITEM
// ---------------------------------------

function InfoItem({ label, value }) {
  return (
    <div className="p-4 bg-[#faf9f6] border border-[#eeeae2] rounded-xl min-w-0">

      <p className="text-xs font-medium text-[#84909f] mb-2">
        {label}
      </p>

      <p className="text-sm font-semibold text-[#14243a] break-all">
        {value || "—"}
      </p>

    </div>
  );
}


// ---------------------------------------
// SUMMARY CARD
// ---------------------------------------

function SummaryCard({ title, value, icon: Icon, color }) {

  const styles = {
    navy: "bg-[#e9eef5] text-[#14243a]",
    teal: "bg-[#e1f2ef] text-[#087e83]",
    gold: "bg-[#f8f0dc] text-[#a77920]",
  };

  return (
    <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm">

      <div className="flex items-center justify-between">

        <div>

          <p className="text-sm text-[#64748b] font-medium">
            {title}
          </p>

          <h3 className="text-3xl font-bold text-[#14243a] mt-3">
            {value}
          </h3>

        </div>

        <div className={`p-3 rounded-xl ${styles[color]}`}>
          <Icon size={22} />
        </div>

      </div>

    </div>
  );
}


export default ChainOfCustody;
