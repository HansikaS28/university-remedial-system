import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import {
  UploadCloud,
  FileSpreadsheet,
  AlertCircle,
  CheckCircle2,
  Sliders,
  RefreshCw,
  Info,
  Check,
  AlertTriangle,
  Users,
  BookOpen
} from 'lucide-react';

interface ExtractedRecord {
  usn: string;
  name: string;
  subject: string;
  marks: number;
  department?: string;
  semester?: number;
  is_duplicate: boolean;
  validation_errors: string[];
  status?: string;
}

interface PreviewData {
  filename: string;
  file_type: string;
  detected_subjects: string[];
  total_records: number;
  unique_students: number;
  records: ExtractedRecord[];
  has_errors: boolean;
  error_summary: string[];
  default_criteria?: Record<string, number>;
}

export const UploadMarksheet: React.FC = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [criteria, setCriteria] = useState<Record<string, number>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const navigate = useNavigate();

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setError(null);
      setSuccessMsg(null);
    }
  };

  const handleUploadAndParse = async () => {
    if (!selectedFile) {
      setError('Please select an Excel (.xlsx, .xls), CSV (.csv), PDF, or Word file.');
      return;
    }

    setUploading(true);
    setError(null);

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      const res = await api.post('/teacher/upload-marksheet', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      const data: PreviewData = res.data;
      setPreview(data);

      // Default criteria: 40 marks for each detected subject
      const initialCriteria: Record<string, number> = {};
      data.detected_subjects.forEach((sub) => {
        initialCriteria[sub] = data.default_criteria?.[sub] ?? 40.0;
      });
      setCriteria(initialCriteria);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to parse marksheet. Verify file structure.');
      setPreview(null);
    } finally {
      setUploading(false);
    }
  };

  const handleRecordChange = (
    index: number,
    field: 'usn' | 'name' | 'subject' | 'marks',
    value: string
  ) => {
    if (!preview) return;
    const updated = [...preview.records];
    if (field === 'marks') {
      const numVal = parseFloat(value) || 0;
      updated[index] = { ...updated[index], marks: numVal };
    } else {
      updated[index] = { ...updated[index], [field]: value };
    }

    // Re-check duplicates across the table
    const seenPairs = new Set<string>();
    for (let i = 0; i < updated.length; i++) {
      const pair = `${updated[i].usn.toUpperCase()}___${updated[i].subject.toUpperCase()}`;
      if (seenPairs.has(pair)) {
        updated[i].is_duplicate = true;
      } else {
        seenPairs.add(pair);
        updated[i].is_duplicate = false;
      }
    }

    setPreview({ ...preview, records: updated });
  };

  const handleCriteriaChange = (subject: string, val: string) => {
    const num = parseFloat(val) || 0;
    setCriteria((prev) => ({
      ...prev,
      [subject]: num,
    }));
  };

  const handleConfirmAndSave = async () => {
    if (!preview) return;
    setSaving(true);
    setError(null);

    try {
      const res = await api.post('/teacher/confirm-marksheet', {
        filename: preview.filename,
        file_type: preview.file_type,
        records: preview.records,
        criteria: criteria,
      });

      setSuccessMsg(
        `Successfully processed ${res.data.processed_students} unique students and saved ${res.data.total_evaluations} subject records. Redirecting to Remedial Roster...`
      );
      setTimeout(() => {
        navigate('/teacher/remedials');
      }, 1500);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to save confirmed marksheet.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Title */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
        <h1 className="text-2xl font-bold text-slate-900">Upload & Verify Student Marksheet</h1>
        <p className="text-sm text-slate-500 mt-1">
          Supports standard marksheet layouts: row-by-row (USN, Student Name, Subject, Marks) and course columns.
        </p>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-sm flex items-start space-x-2.5">
          <AlertCircle className="w-5 h-5 flex-shrink-0 text-red-600 mt-0.5" />
          <div>
            <div className="font-semibold">Processing Notice</div>
            <div>{error}</div>
          </div>
        </div>
      )}

      {successMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-xl text-sm flex items-start space-x-2.5">
          <CheckCircle2 className="w-5 h-5 flex-shrink-0 text-emerald-600 mt-0.5" />
          <div>
            <div className="font-semibold">Success</div>
            <div>{successMsg}</div>
          </div>
        </div>
      )}

      {/* Upload Dropzone */}
      <div className="bg-white p-8 rounded-2xl border-2 border-dashed border-slate-300 hover:border-brand-500 transition text-center shadow-sm">
        <div className="mx-auto w-16 h-16 rounded-2xl bg-brand-50 text-brand-600 flex items-center justify-center mb-4">
          <UploadCloud className="w-8 h-8" />
        </div>
        <h3 className="text-base font-semibold text-slate-800">Select Marksheet Document</h3>
        <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
          Supported files: <b>.xlsx, .xls, .csv, .docx, .pdf</b>. Columns: <b>USN, Student Name, Subject, Marks</b>.
        </p>

        <div className="mt-5 flex flex-col sm:flex-row items-center justify-center gap-3">
          <label className="cursor-pointer inline-flex items-center space-x-2 px-5 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold rounded-lg transition border border-slate-300">
            <span>Browse Computer</span>
            <input
              type="file"
              accept=".xlsx,.xls,.csv,.docx,.pdf"
              onChange={handleFileChange}
              className="hidden"
            />
          </label>

          {selectedFile && (
            <span className="text-xs font-mono font-medium text-brand-700 bg-brand-50 px-3 py-2 rounded-lg border border-brand-200">
              {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
            </span>
          )}

          <button
            type="button"
            disabled={!selectedFile || uploading}
            onClick={handleUploadAndParse}
            className={`inline-flex items-center space-x-2 px-6 py-2.5 text-xs font-semibold rounded-lg text-white shadow-sm transition ${
              !selectedFile || uploading
                ? 'bg-slate-300 cursor-not-allowed'
                : 'bg-brand-600 hover:bg-brand-700'
            }`}
          >
            {uploading ? (
              <>
                <RefreshCw className="w-4 h-4 animate-spin" />
                <span>Extracting Student Data...</span>
              </>
            ) : (
              <>
                <UploadCloud className="w-4 h-4" />
                <span>Upload & Extract Preview</span>
              </>
            )}
          </button>
        </div>

        <div className="mt-6 pt-4 border-t border-slate-100 flex items-center justify-center space-x-2 text-xs text-slate-400">
          <Info className="w-4 h-4 text-blue-500" />
          <span>
            Repeated USNs across different subjects are automatically grouped into unique student profiles.
          </span>
        </div>
      </div>

      {/* Preview Section */}
      {preview && (
        <div className="space-y-6">
          {/* Summary KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-3">
              <div className="p-3 bg-blue-50 text-blue-600 rounded-lg">
                <Users className="w-5 h-5" />
              </div>
              <div>
                <div className="text-xl font-bold text-slate-900">{preview.unique_students}</div>
                <div className="text-xs text-slate-500">Unique Students Detected</div>
              </div>
            </div>

            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-3">
              <div className="p-3 bg-emerald-50 text-emerald-600 rounded-lg">
                <FileSpreadsheet className="w-5 h-5" />
              </div>
              <div>
                <div className="text-xl font-bold text-slate-900">{preview.total_records}</div>
                <div className="text-xs text-slate-500">Total Subject Records</div>
              </div>
            </div>

            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-3">
              <div className="p-3 bg-indigo-50 text-indigo-600 rounded-lg">
                <BookOpen className="w-5 h-5" />
              </div>
              <div>
                <div className="text-xl font-bold text-slate-900">{preview.detected_subjects.length}</div>
                <div className="text-xs text-slate-500">Distinct Subjects</div>
              </div>
            </div>
          </div>

          {/* Step 1: Configure Eligibility Criteria */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
            <div className="flex items-center space-x-2.5 mb-2">
              <Sliders className="w-5 h-5 text-brand-600" />
              <h2 className="text-base font-bold text-slate-900">Configure Minimum Marks Criteria (Pass Threshold)</h2>
            </div>
            <p className="text-xs text-slate-500 mb-5">
              Specify the minimum required passing marks for each subject. Scores below this threshold will automatically be segregated into Remedial Classes.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {preview.detected_subjects.map((sub) => (
                <div key={sub} className="bg-slate-50 p-4 rounded-xl border border-slate-200">
                  <label className="block text-xs font-bold text-slate-800 uppercase mb-1">{sub}</label>
                  <div className="flex items-center space-x-2">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      value={criteria[sub] ?? 40}
                      onChange={(e) => handleCriteriaChange(sub, e.target.value)}
                      className="w-full px-3 py-1.5 text-xs font-mono font-bold bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                    />
                    <span className="text-xs font-medium text-slate-500">/ 100</span>
                  </div>
                  <div className="text-[10px] text-slate-400 mt-1">Default criteria: 40 marks</div>
                </div>
              ))}
            </div>
          </div>

          {/* Step 2: Extracted Student Records Table (Editable) */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="p-5 border-b border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Extracted Marks Preview ({preview.total_records} Records &bull; {preview.unique_students} Unique Students)
                </h2>
                <p className="text-xs text-slate-500">
                  Review the extracted marks. You can edit any cell directly before confirming.
                </p>
              </div>

              <button
                type="button"
                disabled={saving}
                onClick={handleConfirmAndSave}
                className="inline-flex items-center space-x-2 px-6 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg shadow-md transition disabled:opacity-50"
              >
                {saving ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    <span>Analyzing & Saving...</span>
                  </>
                ) : (
                  <>
                    <Check className="w-4 h-4" />
                    <span>Confirm & Segregate Students</span>
                  </>
                )}
              </button>
            </div>

            <div className="overflow-x-auto max-h-[520px] custom-scrollbar">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase font-semibold sticky top-0 border-b border-slate-200 z-10">
                  <tr>
                    <th className="px-5 py-3">#</th>
                    <th className="px-5 py-3">USN</th>
                    <th className="px-5 py-3">Student Name</th>
                    <th className="px-5 py-3">Subject</th>
                    <th className="px-5 py-3 text-center">Marks</th>
                    <th className="px-5 py-3 text-center">Status</th>
                    <th className="px-5 py-3 text-center">Validation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {preview.records.map((rec, idx) => {
                    const minReq = criteria[rec.subject] ?? 40;
                    const isEligible = rec.marks >= minReq;
                    return (
                      <tr
                        key={idx}
                        className={`hover:bg-slate-50/70 transition ${
                          rec.is_duplicate ? 'bg-amber-50/50' : rec.validation_errors.length > 0 ? 'bg-red-50/30' : ''
                        }`}
                      >
                        <td className="px-5 py-3 text-slate-400 font-mono">{idx + 1}</td>
                        <td className="px-5 py-3">
                          <input
                            type="text"
                            value={rec.usn}
                            onChange={(e) => handleRecordChange(idx, 'usn', e.target.value)}
                            className="font-mono font-bold text-slate-900 border border-slate-200 rounded px-2.5 py-1 text-xs w-32 focus:outline-none focus:border-brand-500"
                          />
                        </td>
                        <td className="px-5 py-3">
                          <input
                            type="text"
                            value={rec.name}
                            onChange={(e) => handleRecordChange(idx, 'name', e.target.value)}
                            className="text-slate-800 border border-slate-200 rounded px-2.5 py-1 text-xs w-44 focus:outline-none focus:border-brand-500 font-medium"
                          />
                        </td>
                        <td className="px-5 py-3">
                          <input
                            type="text"
                            value={rec.subject}
                            onChange={(e) => handleRecordChange(idx, 'subject', e.target.value)}
                            className="font-semibold text-slate-800 border border-slate-200 rounded px-2.5 py-1 text-xs w-44 focus:outline-none focus:border-brand-500"
                          />
                        </td>
                        <td className="px-5 py-3 text-center">
                          <input
                            type="number"
                            min="0"
                            max="100"
                            value={rec.marks}
                            onChange={(e) => handleRecordChange(idx, 'marks', e.target.value)}
                            className={`w-16 text-center font-bold px-2 py-1 rounded border text-xs ${
                              isEligible
                                ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                                : 'bg-red-50 text-red-700 border-red-300'
                            }`}
                          />
                        </td>
                        <td className="px-5 py-3 text-center whitespace-nowrap">
                          {isEligible ? (
                            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200 shadow-sm">
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" aria-hidden="true" />
                              <span>ELIGIBLE</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 border border-red-200 shadow-sm">
                              <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" aria-hidden="true" />
                              <span>REMEDIAL REQUIRED</span>
                            </span>
                          )}
                        </td>
                        <td className="px-5 py-3 text-center">
                          {rec.is_duplicate ? (
                            <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">
                              <AlertTriangle className="w-3 h-3" />
                              <span>Duplicate (USN + Subject)</span>
                            </span>
                          ) : rec.validation_errors.length > 0 ? (
                            <span
                              className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-800"
                              title={rec.validation_errors.join('; ')}
                            >
                              <AlertCircle className="w-3 h-3" />
                              <span>Error</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-700">
                              <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                              <span>Valid</span>
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
