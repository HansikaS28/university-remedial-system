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
  BookOpen,
  KeyRound,
  Copy,
  Download,
  ArrowRight
} from 'lucide-react';

interface ProvisionedCredential {
  student_id: number;
  usn: string;
  name: string;
  username: string;
  temporary_password: string;
  must_change_password: boolean;
}

interface ExtractedRecord {
  usn: string;
  name: string;
  subject: string;
  marks: number;
  max_marks?: number | null;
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
  detected_max_marks?: Record<string, number>;
}

export const UploadMarksheet: React.FC = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [criteria, setCriteria] = useState<Record<string, number | ''>>({});
  const [maxMarksMap, setMaxMarksMap] = useState<Record<string, number | ''>>({});
  const [examMaxMarks, setExamMaxMarks] = useState<number | ''>(100);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [provisionedCredentials, setProvisionedCredentials] = useState<ProvisionedCredential[]>([]);
  const [copiedUsn, setCopiedUsn] = useState<string | null>(null);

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

      // Initialize per-subject max marks from file if present, otherwise use current examMaxMarks
      const baseExamMax = typeof examMaxMarks === 'number' && examMaxMarks > 0 ? examMaxMarks : 100;
      const initialMaxMarks: Record<string, number | ''> = {};
      const initialCriteria: Record<string, number | ''> = {};
      data.detected_subjects.forEach((sub) => {
        const subMax = data.detected_max_marks?.[sub] ?? baseExamMax;
        initialMaxMarks[sub] = subMax;
        initialCriteria[sub] = data.default_criteria?.[sub] ?? Math.round(subMax * 0.4 * 100) / 100;
      });
      const detectedVals = Object.values(initialMaxMarks);
      if (detectedVals.length > 0 && detectedVals.every((v) => v === detectedVals[0])) {
        setExamMaxMarks(detectedVals[0]);
      }
      setMaxMarksMap(initialMaxMarks);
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
    if (val === '') {
      setCriteria((prev) => ({ ...prev, [subject]: '' }));
      return;
    }
    const num = parseFloat(val);
    if (!Number.isNaN(num)) {
      setCriteria((prev) => ({ ...prev, [subject]: num }));
    }
  };

  const handleSubjectMaxMarksChange = (subject: string, val: string) => {
    if (val === '') {
      setMaxMarksMap((prev) => ({ ...prev, [subject]: '' }));
      return;
    }
    const num = parseFloat(val);
    if (!Number.isNaN(num)) {
      setMaxMarksMap((prev) => ({ ...prev, [subject]: num }));
      if (preview && num > 0) {
        setPreview({
          ...preview,
          records: preview.records.map((r) =>
            r.subject === subject ? { ...r, max_marks: num } : r
          ),
        });
      }
    }
  };

  const handleApplyExamMaxMarks = (newMax: number) => {
    if (!preview || newMax <= 0) return;
    setExamMaxMarks(newMax);
    const updatedMaxMap: Record<string, number | ''> = {};
    preview.detected_subjects.forEach((sub) => {
      updatedMaxMap[sub] = newMax;
    });
    setMaxMarksMap(updatedMaxMap);
    setPreview({
      ...preview,
      records: preview.records.map((r) => ({ ...r, max_marks: newMax })),
    });
  };

  const handleConfirmAndSave = async () => {
    if (!preview) return;
    setError(null);

    const numericCriteria: Record<string, number> = {};
    const numericMaxMarksMap: Record<string, number> = {};

    // Validate max marks and passing thresholds before saving
    for (const sub of preview.detected_subjects) {
      const rawSubMax = maxMarksMap[sub];
      const rawSubMin = criteria[sub];
      if (rawSubMax === '' || rawSubMax === undefined || Number(rawSubMax) <= 0) {
        setError(`Please enter a valid maximum marks (> 0) for "${sub}".`);
        return;
      }
      const subMax = Number(rawSubMax);
      if (rawSubMin === '' || rawSubMin === undefined || Number(rawSubMin) < 0 || Number(rawSubMin) > subMax) {
        setError(`Passing marks for "${sub}" must be between 0 and ${subMax}.`);
        return;
      }
      numericMaxMarksMap[sub] = subMax;
      numericCriteria[sub] = Number(rawSubMin);
    }

    for (let i = 0; i < preview.records.length; i++) {
      const rec = preview.records[i];
      const recMax = rec.max_marks ?? numericMaxMarksMap[rec.subject] ?? (typeof examMaxMarks === 'number' && examMaxMarks > 0 ? examMaxMarks : 100);
      if (rec.marks < 0 || rec.marks > recMax) {
        setError(`Row ${i + 1} (${rec.usn} - ${rec.subject}): Marks (${rec.marks}) must be between 0 and ${recMax}.`);
        return;
      }
    }

    setSaving(true);

    try {
      const res = await api.post('/teacher/confirm-marksheet', {
        filename: preview.filename,
        file_type: preview.file_type,
        records: preview.records.map((r) => ({
          ...r,
          max_marks: r.max_marks ?? numericMaxMarksMap[r.subject],
        })),
        criteria: numericCriteria,
        max_marks_map: numericMaxMarksMap,
        default_max_marks: typeof examMaxMarks === 'number' && examMaxMarks > 0 ? examMaxMarks : undefined,
      });

      const provisioned: ProvisionedCredential[] = res.data.provisioned_accounts || [];
      setProvisionedCredentials(provisioned);

      if (provisioned.length > 0) {
        setSuccessMsg(
          `Processed ${res.data.processed_students} unique students (${res.data.total_evaluations} records) and created ${provisioned.length} new student account(s). Save or download the temporary passwords below before leaving.`
        );
      } else {
        setSuccessMsg(
          `Successfully processed ${res.data.processed_students} unique students and saved ${res.data.total_evaluations} subject records (existing student accounts preserved). Redirecting to Remedial Roster...`
        );
        setTimeout(() => {
          navigate('/teacher/remedials');
        }, 1500);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to save confirmed marksheet.');
    } finally {
      setSaving(false);
    }
  };

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedUsn(label);
      setTimeout(() => setCopiedUsn(null), 2000);
    } catch {
      // Fallback ignored if clipboard permissions are blocked
    }
  };

  const downloadCredentialsCsv = () => {
    if (provisionedCredentials.length === 0) return;
    const escapeCsv = (val: string) => `"${String(val).replace(/"/g, '""')}"`;
    const rows = [
      ['USN (Username)', 'Student Name', 'Temporary Password', 'Note'].map(escapeCsv).join(','),
      ...provisionedCredentials.map((c) =>
        [c.usn, c.name, c.temporary_password, 'Password change required on first login']
          .map(escapeCsv)
          .join(',')
      ),
    ];
    const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'new_student_temporary_credentials.csv';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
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

      {provisionedCredentials.length > 0 && (
        <div className="bg-white rounded-2xl border-2 border-amber-300 shadow-sm overflow-hidden">
          <div className="p-5 bg-amber-50/80 border-b border-amber-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3">
            <div className="flex items-start space-x-3">
              <div className="p-2 bg-amber-100 text-amber-700 rounded-lg">
                <KeyRound className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Newly Provisioned Student Credentials ({provisionedCredentials.length})
                </h2>
                <p className="text-xs text-amber-900 mt-0.5">
                  Shown once only — plaintext passwords are never stored. Students will be required to change their temporary password on first login.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={downloadCredentialsCsv}
                className="inline-flex items-center space-x-1.5 px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg border border-slate-300 transition"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download CSV</span>
              </button>
              <button
                type="button"
                onClick={() => navigate('/teacher/remedials')}
                className="inline-flex items-center space-x-1.5 px-3.5 py-1.5 bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold rounded-lg transition"
              >
                <span>Continue to Remedial Roster</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
                <tr>
                  <th className="px-5 py-3">Student USN (Username)</th>
                  <th className="px-5 py-3">Student Name</th>
                  <th className="px-5 py-3">One-Time Temporary Password</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {provisionedCredentials.map((cred) => (
                  <tr key={cred.usn} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-mono font-bold text-slate-900">{cred.username}</td>
                    <td className="px-5 py-3 font-medium text-slate-800">{cred.name}</td>
                    <td className="px-5 py-3 font-mono font-bold text-brand-700">
                      <span className="bg-slate-100 px-2.5 py-1 rounded border border-slate-200">
                        {cred.temporary_password}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        type="button"
                        onClick={() =>
                          copyText(`USN: ${cred.username}\nPassword: ${cred.temporary_password}`, cred.usn)
                        }
                        className="inline-flex items-center space-x-1 px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded text-xs font-semibold transition"
                      >
                        <Copy className="w-3.5 h-3.5" />
                        <span>{copiedUsn === cred.usn ? 'Copied' : 'Copy'}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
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

          {/* Step 1: Configure Maximum Marks & Eligibility Criteria */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 mb-4">
              <div>
                <div className="flex items-center space-x-2.5 mb-1">
                  <Sliders className="w-5 h-5 text-brand-600" />
                  <h2 className="text-base font-bold text-slate-900">Configure Exam Maximum Marks & Pass Thresholds</h2>
                </div>
                <p className="text-xs text-slate-500">
                  Set the exam maximum marks (e.g., 50, 80, 100, or custom) and minimum passing threshold for each subject.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2 bg-slate-50 px-3 py-2 rounded-xl border border-slate-200">
                <span className="text-xs font-semibold text-slate-600">Exam Max Marks:</span>
                {[50, 80, 100].map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => handleApplyExamMaxMarks(preset)}
                    className={`px-2.5 py-1 text-xs font-bold rounded-lg transition border ${
                      examMaxMarks === preset
                        ? 'bg-brand-600 text-white border-brand-600 shadow-sm'
                        : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-100'
                    }`}
                  >
                    {preset}
                  </button>
                ))}
                <input
                  type="number"
                  min="1"
                  aria-label="Custom exam maximum marks"
                  value={examMaxMarks}
                  onChange={(e) => {
                    const raw = e.target.value;
                    if (raw === '') {
                      setExamMaxMarks('');
                      return;
                    }
                    const val = parseFloat(raw);
                    if (!Number.isNaN(val)) {
                      setExamMaxMarks(val);
                      if (val > 0) {
                        handleApplyExamMaxMarks(val);
                      }
                    }
                  }}
                  className="w-20 px-2 py-1 text-xs font-mono font-bold bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {preview.detected_subjects.map((sub) => {
                const rawSubMax = maxMarksMap[sub];
                const rawSubMin = criteria[sub];
                const isEmptyInput = rawSubMax === '' || rawSubMin === '' || rawSubMax === undefined || rawSubMin === undefined;
                const subMax = typeof rawSubMax === 'number' ? rawSubMax : 0;
                const subMin = typeof rawSubMin === 'number' ? rawSubMin : 0;
                const isThresholdInvalid = isEmptyInput || subMax <= 0 || subMin < 0 || subMin > subMax;
                const passRate = subMax > 0 ? ((subMin / subMax) * 100).toFixed(0) : '0';

                return (
                  <div
                    key={sub}
                    className={`p-4 rounded-xl border ${
                      isThresholdInvalid ? 'bg-red-50/50 border-red-300' : 'bg-slate-50 border-slate-200'
                    }`}
                  >
                    <label className="block text-xs font-bold text-slate-800 uppercase mb-2">{sub}</label>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <span className="block text-[10px] font-semibold text-slate-500 mb-1">Passing Marks</span>
                        <input
                          type="number"
                          min="0"
                          max={subMax > 0 ? subMax : undefined}
                          value={rawSubMin ?? ''}
                          onChange={(e) => handleCriteriaChange(sub, e.target.value)}
                          className="w-full px-2.5 py-1.5 text-xs font-mono font-bold bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                        />
                      </div>
                      <div>
                        <span className="block text-[10px] font-semibold text-slate-500 mb-1">Max Marks</span>
                        <input
                          type="number"
                          min="1"
                          value={rawSubMax ?? ''}
                          onChange={(e) => handleSubjectMaxMarksChange(sub, e.target.value)}
                          className="w-full px-2.5 py-1.5 text-xs font-mono font-bold bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                        />
                      </div>
                    </div>
                    <div className={`text-[10px] mt-1.5 font-medium ${isThresholdInvalid ? 'text-red-600' : 'text-slate-500'}`}>
                      {rawSubMax === '' || subMax <= 0
                        ? 'Enter valid max marks (> 0)'
                        : rawSubMin === ''
                        ? 'Enter passing marks'
                        : isThresholdInvalid
                        ? `Invalid: Passing marks must be 0 - ${subMax}`
                        : `Pass Criteria: ${subMin} / ${subMax} (${passRate}%)`}
                    </div>
                  </div>
                );
              })}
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
                    const fallbackExamMax = typeof examMaxMarks === 'number' && examMaxMarks > 0 ? examMaxMarks : 100;
                    const rawSubMax = maxMarksMap[rec.subject];
                    const subMax = typeof rawSubMax === 'number' && rawSubMax > 0 ? rawSubMax : fallbackExamMax;
                    const recMax = rec.max_marks ?? subMax;
                    const rawCriteria = criteria[rec.subject];
                    const rawMinReq = typeof rawCriteria === 'number' ? rawCriteria : Math.round(subMax * 0.4 * 100) / 100;
                    const effectiveMin =
                      recMax > 0 && subMax > 0 && recMax !== subMax
                        ? Math.round((rawMinReq / subMax) * recMax * 100) / 100
                        : rawMinReq;
                    const isEligible = rec.marks >= effectiveMin;
                    const isOutOfBounds = rec.marks < 0 || (recMax > 0 && rec.marks > recMax);
                    return (
                      <tr
                        key={idx}
                        className={`hover:bg-slate-50/70 transition ${
                          rec.is_duplicate ? 'bg-amber-50/50' : (rec.validation_errors.length > 0 || isOutOfBounds) ? 'bg-red-50/30' : ''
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
                        <td className="px-5 py-3 text-center whitespace-nowrap">
                          <div className="inline-flex items-center space-x-1">
                            <input
                              type="number"
                              min="0"
                              max={recMax > 0 ? recMax : undefined}
                              value={rec.marks}
                              onChange={(e) => handleRecordChange(idx, 'marks', e.target.value)}
                              className={`w-16 text-center font-bold px-2 py-1 rounded border text-xs ${
                                isOutOfBounds
                                  ? 'bg-red-100 text-red-800 border-red-400'
                                  : isEligible
                                  ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                                  : 'bg-red-50 text-red-700 border-red-300'
                              }`}
                            />
                            <span className="text-xs font-mono text-slate-500">/ {recMax}</span>
                          </div>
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
                          ) : (rec.validation_errors.length > 0 || isOutOfBounds) ? (
                            <span
                              className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-800"
                              title={
                                isOutOfBounds
                                  ? `Marks (${rec.marks}) must be between 0 and ${recMax}`
                                  : rec.validation_errors.join('; ')
                              }
                            >
                              <AlertCircle className="w-3 h-3" />
                              <span>Invalid</span>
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
