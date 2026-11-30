import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import {
  UploadCloud,
  FileSpreadsheet,
  FileText,
  AlertCircle,
  CheckCircle2,
  Sliders,
  Trash2,
  RefreshCw,
  Info,
  Check,
  AlertTriangle
} from 'lucide-react';

interface ExtractedRecord {
  usn: string;
  name: string;
  department?: string;
  semester?: number;
  marks: Record<string, number>;
  is_duplicate: boolean;
  validation_errors: string[];
}

interface PreviewData {
  filename: string;
  file_type: string;
  detected_subjects: string[];
  total_records: number;
  records: ExtractedRecord[];
  has_errors: boolean;
  error_summary: string[];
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
      setError('Please select an Excel, CSV, PDF, or Word file.');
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

      // Initialize criteria defaults (20 marks)
      const initialCriteria: Record<string, number> = {};
      data.detected_subjects.forEach((sub) => {
        initialCriteria[sub] = 20.0;
      });
      setCriteria(initialCriteria);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to parse marksheet. Verify file structure.');
      setPreview(null);
    } finally {
      setUploading(false);
    }
  };

  const handleRecordChange = (index: number, field: 'usn' | 'name', value: string) => {
    if (!preview) return;
    const updated = [...preview.records];
    updated[index] = { ...updated[index], [field]: value };
    setPreview({ ...preview, records: updated });
  };

  const handleMarkChange = (recordIndex: number, subject: string, val: string) => {
    if (!preview) return;
    const numVal = parseFloat(val) || 0;
    const updated = [...preview.records];
    updated[recordIndex] = {
      ...updated[recordIndex],
      marks: {
        ...updated[recordIndex].marks,
        [subject]: numVal,
      },
    };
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
        `Successfully processed ${res.data.processed_students} students with ${res.data.total_evaluations} evaluated marks. Redirecting to Remedial Roster...`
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
          Upload semester examination sheets in Excel (.xlsx, .xls), CSV (.csv), Word (.docx), or PDF (.pdf) format.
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
          Supported files: <b>.xlsx, .xls, .csv, .docx, .pdf</b>. Columns: USN, Student Name, Subject Marks.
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

        {/* Note on sample test files */}
        <div className="mt-6 pt-4 border-t border-slate-100 flex items-center justify-center space-x-2 text-xs text-slate-400">
          <Info className="w-4 h-4 text-blue-500" />
          <span>
            Ready-to-test sample files generated in <code>backend/sample_files/</code>: <b>sample_marksheet.xlsx, .csv, .docx, .pdf</b>
          </span>
        </div>
      </div>

      {/* Preview Section */}
      {preview && (
        <div className="space-y-6">
          {/* Step 1: Configure Eligibility Criteria */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
            <div className="flex items-center space-x-2.5 mb-2">
              <Sliders className="w-5 h-5 text-brand-600" />
              <h2 className="text-base font-bold text-slate-900">Define Minimum Eligibility Criteria (Pass Marks)</h2>
            </div>
            <p className="text-xs text-slate-500 mb-5">
              Specify the minimum marks required for each detected subject. Students scoring below this threshold will automatically be segregated into Remedial Classes.
            </p>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {preview.detected_subjects.map((sub) => (
                <div key={sub} className="bg-slate-50 p-3.5 rounded-xl border border-slate-200">
                  <label className="block text-xs font-bold text-slate-800 uppercase mb-1">{sub}</label>
                  <div className="flex items-center space-x-2">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      value={criteria[sub] ?? 20}
                      onChange={(e) => handleCriteriaChange(sub, e.target.value)}
                      className="w-full px-3 py-1.5 text-xs font-mono font-bold bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                    />
                    <span className="text-xs font-medium text-slate-500">/ 50</span>
                  </div>
                  <div className="text-[10px] text-slate-400 mt-1">Default: 20 marks</div>
                </div>
              ))}
            </div>
          </div>

          {/* Step 2: Extracted Student Records Table (Editable) */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="p-5 border-b border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Extracted Marks Preview ({preview.records.length} Students Detected)
                </h2>
                <p className="text-xs text-slate-500">
                  Review extracted fields. You can correct USN, Student Name, or marks directly in the cells before confirming.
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

            <div className="overflow-x-auto max-h-[480px] custom-scrollbar">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-600 uppercase font-semibold sticky top-0 border-b border-slate-200 z-10">
                  <tr>
                    <th className="px-4 py-3">#</th>
                    <th className="px-4 py-3">USN</th>
                    <th className="px-4 py-3">Student Name</th>
                    {preview.detected_subjects.map((sub) => (
                      <th key={sub} className="px-4 py-3 text-center">
                        {sub} (Min {criteria[sub] ?? 20})
                      </th>
                    ))}
                    <th className="px-4 py-3 text-center">Verification</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {preview.records.map((rec, idx) => (
                    <tr
                      key={idx}
                      className={`hover:bg-slate-50/70 transition ${
                        rec.is_duplicate ? 'bg-amber-50/50' : rec.validation_errors.length > 0 ? 'bg-red-50/30' : ''
                      }`}
                    >
                      <td className="px-4 py-2.5 text-slate-400 font-mono">{idx + 1}</td>
                      <td className="px-4 py-2.5">
                        <input
                          type="text"
                          value={rec.usn}
                          onChange={(e) => handleRecordChange(idx, 'usn', e.target.value)}
                          className="font-mono font-bold text-slate-900 border border-slate-200 rounded px-2 py-1 text-xs w-32 focus:outline-none focus:border-brand-500"
                        />
                      </td>
                      <td className="px-4 py-2.5">
                        <input
                          type="text"
                          value={rec.name}
                          onChange={(e) => handleRecordChange(idx, 'name', e.target.value)}
                          className="text-slate-800 border border-slate-200 rounded px-2 py-1 text-xs w-44 focus:outline-none focus:border-brand-500"
                        />
                      </td>
                      {preview.detected_subjects.map((sub) => {
                        const mark = rec.marks[sub] ?? 0;
                        const min = criteria[sub] ?? 20;
                        const isRem = mark < min;
                        return (
                          <td key={sub} className="px-4 py-2.5 text-center">
                            <div className="inline-flex items-center space-x-1">
                              <input
                                type="number"
                                min="0"
                                max="100"
                                value={mark}
                                onChange={(e) => handleMarkChange(idx, sub, e.target.value)}
                                className={`w-14 text-center font-bold px-1.5 py-1 rounded border text-xs ${
                                  isRem
                                    ? 'bg-red-50 text-red-700 border-red-300'
                                    : 'bg-emerald-50 text-emerald-800 border-emerald-300'
                                }`}
                              />
                            </div>
                          </td>
                        );
                      })}
                      <td className="px-4 py-2.5 text-center">
                        {rec.is_duplicate ? (
                          <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">
                            <AlertTriangle className="w-3 h-3" />
                            <span>Duplicate USN</span>
                          </span>
                        ) : rec.validation_errors.length > 0 ? (
                          <span
                            className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-800"
                            title={rec.validation_errors.join('; ')}
                          >
                            <AlertCircle className="w-3 h-3" />
                            <span>Error</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-700">
                            <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                            <span>Valid</span>
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
