'use client';

import { useState, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { useUserStore } from '@/lib/stores/userStore';
import axios from 'axios';
import { AxiosError } from 'axios';
import { toast } from '@/Hooks/useToast';
import { sessionLoggedOut } from '@/lib/utils';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import HospitalAdminPanel from '@/Components/UI/HospitalAdminPanel';
import {
  Upload,
  FileText,
  Trash2,
  AlertCircle,
  CheckCircle2,
  Activity,
  Database,
  ArrowUpCircle,
  FileCheck,
  TableProperties,
  Hash,
  Type,
  Calendar,
  ToggleLeft,
  Search,
  ChevronDown,
} from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Badge } from '@/Components/UI/Badge';
import { HOSPITAL_ADMIN_UPLOAD } from '@/lib/constants';

// ─── Constants ────────────────────────────────────────────────────────────────

const MAX_FILE_SIZE = 100 * 1024 * 1024; // 100 MB

type ColumnType = 'INTEGER' | 'TEXT' | 'TIMESTAMP' | 'FLOAT';

interface SchemaColumn {
  name: string;
  type: ColumnType;
  description: string;
  example?: string;
}

const SCHEMA_COLUMNS: SchemaColumn[] = [
  { name: 'data_year',            type: 'INTEGER',   description: 'Source year',                          example: '2021, 2022' },
  { name: 'medical_unit',         type: 'TEXT',      description: 'Hospital code',                        example: '3747003N' },
  { name: 'command',              type: 'TEXT',      description: 'Military command region' },
  { name: 'category',             type: 'TEXT',      description: 'Personnel category',                   example: 'OR / JCO / OFFICER / RECRUIT / MNS / CADET / CIVIL' },
  { name: 'rank',                 type: 'TEXT',      description: 'Specific rank',                        example: 'Sep, NK, Hav, Lt, Capt' },
  { name: 'rank_tier',            type: 'TEXT',      description: 'Broad rank group',                     example: 'ENLISTED / JCO / OFFICER / SPECIALIST' },
  { name: 'relation',             type: 'TEXT',      description: 'Soldier or family member',             example: 'SELF / DEPENDENTS' },
  { name: 'relationship',         type: 'TEXT',      description: 'Specific relationship',                example: 'SELF / WIFEOF / SONOF / MOTHEROF / FATHEROF' },
  { name: 'sex',                  type: 'TEXT',      description: 'Patient sex',                          example: 'M / F' },
  { name: 'age_year',             type: 'INTEGER',   description: 'Patient age in years' },
  { name: 'age_month',            type: 'INTEGER',   description: 'Patient age in months' },
  { name: 'age_days',             type: 'INTEGER',   description: 'Patient age in days' },
  { name: 'age_composite_days',   type: 'INTEGER',   description: 'Total age in days (composite)' },
  { name: 'age_group',            type: 'TEXT',      description: 'Age bracket',                          example: 'CHILD / ADULT / ELDERLY' },
  { name: 'name',                 type: 'TEXT',      description: 'Patient name' },
  { name: 'admsn_type',           type: 'TEXT',      description: 'Admission type',                       example: 'FRESH / TRANSFER / READMITTED / FOUNDDEAD' },
  { name: 'admsn_date',           type: 'TIMESTAMP', description: 'Date of admission',                    example: 'YYYY-MM-DD' },
  { name: 'dschrg_date',          type: 'TIMESTAMP', description: 'Date of discharge',                    example: 'YYYY-MM-DD' },
  { name: 'los_days',             type: 'INTEGER',   description: 'Length of stay in days' },
  { name: 'los_category',         type: 'TEXT',      description: 'LOS bracket',                          example: 'SHORT / MEDIUM / LONG / EXTENDED' },
  { name: 'disposal',             type: 'TEXT',      description: 'Patient outcome',                      example: 'DSCHRGHOME / DSCHRGUNIT / DEATH / S/L / TRANSFER' },
  { name: 'diagnosis',            type: 'TEXT',      description: 'Raw diagnosis text' },
  { name: 'diagnosis_code1d',     type: 'TEXT',      description: 'ICD-10 discharge code',                example: 'I10, A09, O82.0' },
  { name: 'disease_standard_name',type: 'TEXT',      description: 'WHO standardised disease name' },
  { name: 'icd_chapter',          type: 'TEXT',      description: 'ICD chapter letter',                   example: 'A through Z' },
  { name: 'icd_chapter_name',     type: 'TEXT',      description: 'Full ICD chapter name' },
  { name: 'is_death',             type: 'INTEGER',   description: 'Mortality flag',                       example: '1 = died, 0 = survived' },
  { name: 'is_newborn',           type: 'INTEGER',   description: 'Newborn flag',                         example: '1 = newborn baby' },
  { name: 'is_transfer_in',       type: 'INTEGER',   description: 'Transfer-in flag',                     example: '1 = transferred in' },
  { name: 'nbb_weight',           type: 'FLOAT',     description: 'Newborn weight in grams',              example: 'NULL if not newborn' },
  { name: 'persnl_no',            type: 'TEXT',      description: "Soldier's service number" },
  { name: 'persnl_name',          type: 'TEXT',      description: 'Serving soldier name (for dependents)' },
  { name: 'formation',            type: 'TEXT',      description: 'Military formation' },
  { name: 'station',              type: 'TEXT',      description: 'Posting station' },
  { name: 'season',               type: 'TEXT',      description: 'Season of admission',                  example: 'SUMMER / MONSOON / AUTUMN / WINTER' },
];

const TYPE_META: Record<ColumnType, { icon: React.ReactNode; color: string; bg: string }> = {
  INTEGER:   { icon: <Hash className="h-3 w-3" />,      color: 'text-blue-600',   bg: 'bg-blue-50 border-blue-200' },
  TEXT:      { icon: <Type className="h-3 w-3" />,      color: 'text-violet-600', bg: 'bg-violet-50 border-violet-200' },
  TIMESTAMP: { icon: <Calendar className="h-3 w-3" />,  color: 'text-amber-600',  bg: 'bg-amber-50 border-amber-200' },
  FLOAT:     { icon: <ToggleLeft className="h-3 w-3" />,color: 'text-emerald-600',bg: 'bg-emerald-50 border-emerald-200' },
};

// ─── Sub-components ───────────────────────────────────────────────────────────

const TypeBadge = ({ type }: { type: ColumnType }) => {
  const meta = TYPE_META[type];
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[10px] font-mono font-semibold ${meta.color} ${meta.bg}`}>
      {meta.icon}
      {type}
    </span>
  );
};

const SchemaPanel = () => {
  const [search, setSearch] = useState('');
  const [filterType, setFilterType] = useState<ColumnType | 'ALL'>('ALL');
  const [isExpanded, setIsExpanded] = useState(true);

  const filtered = SCHEMA_COLUMNS.filter(col => {
    const matchSearch =
      col.name.includes(search.toLowerCase()) ||
      col.description.toLowerCase().includes(search.toLowerCase());
    const matchType = filterType === 'ALL' || col.type === filterType;
    return matchSearch && matchType;
  });

  return (
    <Card className="border-border/50 shadow-lg bg-card/50 backdrop-blur-sm overflow-hidden">
      <CardHeader className="border-b border-border/50 bg-muted/30 pb-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <TableProperties className="h-5 w-5 text-army-olive" />
            <div>
              <CardTitle className="text-xl font-bold">Required Schema</CardTitle>
              <CardDescription className="mt-0.5">
                Your Excel columns must match these {SCHEMA_COLUMNS.length} fields exactly
              </CardDescription>
            </div>
          </div>
          <button
            onClick={() => setIsExpanded(v => !v)}
            className="text-muted-foreground hover:text-foreground transition-colors p-1 rounded-md hover:bg-muted"
            aria-label="Toggle schema"
          >
            <ChevronDown className={`h-4 w-4 transition-transform duration-200 ${isExpanded ? '' : '-rotate-90'}`} />
          </button>
        </div>

        {isExpanded && (
          <div className="mt-4 flex flex-col sm:flex-row gap-3">
            {/* Search */}
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
              <input
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Search columns…"
                className="w-full pl-8 pr-3 h-8 text-sm rounded-lg border border-border bg-background focus:outline-none focus:ring-2 focus:ring-army-olive/30 focus:border-army-olive/60 transition-all"
              />
            </div>
            {/* Type filter */}
            <div className="flex gap-1.5 flex-wrap">
              {(['ALL', 'INTEGER', 'TEXT', 'TIMESTAMP', 'FLOAT'] as const).map(t => (
                <button
                  key={t}
                  onClick={() => setFilterType(t)}
                  className={`px-2.5 h-8 rounded-lg text-xs font-semibold border transition-all ${
                    filterType === t
                      ? 'bg-army-olive text-white border-army-olive shadow-sm'
                      : 'bg-background border-border text-muted-foreground hover:border-army-olive/40 hover:text-foreground'
                  }`}
                >
                  {t === 'ALL' ? `All (${SCHEMA_COLUMNS.length})` : t}
                </button>
              ))}
            </div>
          </div>
        )}
      </CardHeader>

      {isExpanded && (
        <CardContent className="p-0">
          {/* Legend */}
          <div className="px-4 py-2 bg-muted/20 border-b border-border/40 grid grid-cols-12 gap-2 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            <span className="col-span-4">Column Name</span>
            <span className="col-span-2">Type</span>
            <span className="col-span-6">Description / Accepted Values</span>
          </div>

          <div className="max-h-[480px] overflow-y-auto divide-y divide-border/30">
            {filtered.length === 0 ? (
              <div className="py-12 text-center text-muted-foreground text-sm">
                No columns match your search.
              </div>
            ) : (
              filtered.map((col, i) => (
                <div
                  key={col.name}
                  className={`grid grid-cols-12 gap-2 px-4 py-3 items-start transition-colors hover:bg-army-olive/5 ${
                    i % 2 === 0 ? 'bg-background' : 'bg-muted/10'
                  }`}
                >
                  {/* Column name */}
                  <div className="col-span-4 flex items-start gap-2 min-w-0">
                    <span className="font-mono text-xs font-semibold text-foreground break-all leading-5">
                      {col.name}
                    </span>
                  </div>

                  {/* Type badge */}
                  <div className="col-span-2">
                    <TypeBadge type={col.type} />
                  </div>

                  {/* Description + example */}
                  <div className="col-span-6 min-w-0">
                    <p className="text-xs text-muted-foreground leading-5">{col.description}</p>
                    {col.example && (
                      <p className="text-[10px] font-mono text-army-olive/80 mt-0.5 break-words">
                        {col.example}
                      </p>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Footer summary */}
          <div className="px-4 py-3 border-t border-border/40 bg-muted/20 flex items-center justify-between text-xs text-muted-foreground">
            <span>
              Showing <span className="font-semibold text-foreground">{filtered.length}</span> of{' '}
              <span className="font-semibold text-foreground">{SCHEMA_COLUMNS.length}</span> columns
            </span>
            <div className="flex items-center gap-3">
              {(['INTEGER', 'TEXT', 'TIMESTAMP', 'FLOAT'] as ColumnType[]).map(t => {
                const count = SCHEMA_COLUMNS.filter(c => c.type === t).length;
                const meta = TYPE_META[t];
                return (
                  <span key={t} className={`flex items-center gap-1 font-medium ${meta.color}`}>
                    {meta.icon} {count} {t}
                  </span>
                );
              })}
            </div>
          </div>
        </CardContent>
      )}
    </Card>
  );
};

// ─── Main Page ────────────────────────────────────────────────────────────────

const HospitalAdminPage = () => {
  const router = useRouter();
  const { role } = useUserStore();
  const [files, setFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFiles = useCallback((selectedFiles: File[]) => {
    const validFiles = selectedFiles.filter(file => {
      const isExcel =
        file.name.toLowerCase().endsWith('.xlsx') ||
        file.name.toLowerCase().endsWith('.xls');
      const isUnderLimit = file.size <= MAX_FILE_SIZE;

      if (!isExcel) {
        toast({ title: 'Invalid File Type', description: `${file.name} is not an Excel file`, variant: 'destructive' });
      }
      if (!isUnderLimit) {
        toast({ title: 'File Too Large', description: `${file.name} exceeds the 100 MB limit`, variant: 'destructive' });
      }
      return isExcel && isUnderLimit;
    });

    setFiles(prev => {
      const existingNames = new Set(prev.map(f => f.name));
      const deduped = validFiles.filter(f => !existingNames.has(f.name));
      if (deduped.length < validFiles.length) {
        toast({ title: 'Duplicate Files Ignored', description: 'One or more files are already in the list.', variant: 'default' });
      }
      return [...prev, ...deduped];
    });
  }, []);

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) handleFiles(Array.from(e.target.files));
  };

  const removeFile = (index: number) => setFiles(prev => prev.filter((_, i) => i !== index));

  const onDragOver  = (e: React.DragEvent) => { e.preventDefault(); setIsDragging(true); };
  const onDragLeave = (e: React.DragEvent) => { e.preventDefault(); setIsDragging(false); };
  const onDrop      = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files) handleFiles(Array.from(e.dataTransfer.files));
  };

  const handleUpload = async () => {
    if (files.length === 0) {
      toast({ title: 'No Files Selected', description: 'Please select at least one file', variant: 'destructive' });
      return;
    }

    setUploading(true);
    setUploadProgress(0);

    try {
      const formData = new FormData();
      files.forEach(file => formData.append('files', file));

      const response = await axios.post(HOSPITAL_ADMIN_UPLOAD, formData, {
        withCredentials: true,
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (progressEvent) => {
          const progress = progressEvent.total
            ? Math.round((progressEvent.loaded * 100) / progressEvent.total)
            : 0;
          setUploadProgress(progress);
        },
      });

      toast({
        title: 'Ingestion Successful',
        description: response.data.message || `${files.length} file(s) ingested successfully`,
      });

      setFiles([]);
      setTimeout(() => window.location.reload(), 1500);
    } catch (error: unknown) {
        const axiosError = error as AxiosError<{ detail?: string }>;

        if (axiosError.response?.status === 401) {
          sessionLoggedOut(axiosError, toast, router);
        } else {
          toast({
            title: 'Upload Failed',
            description: axiosError.response?.data?.detail || 'An error occurred during upload',
            variant: 'destructive',
          });
        }
      } finally {
      setUploading(false);
    }
  };

  return (
    <DashboardLayout title="Hospital Administration" description="Data management and user permissions">
      <div className="max-w-[1600px] mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">

        {/* ── Top Row: Upload + Permissions ──────────────────────────────── */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">

          {/* Left — Upload */}
          <div className="lg:col-span-5 space-y-6">
            <Card className={`border-border/50 shadow-lg bg-card/50 backdrop-blur-sm overflow-hidden relative ${uploading ? 'pointer-events-none' : ''}`}>
              <CardHeader className="border-b border-border/50 bg-muted/30">
                <CardTitle className="flex items-center gap-2 text-xl font-bold">
                  <Upload className="h-5 w-5 text-army-olive" />
                  Data Ingestion
                </CardTitle>
                <CardDescription>
                  Upload Excel files matching the required schema to ingest records into the AI knowledge base
                </CardDescription>
              </CardHeader>
              <CardContent className="p-6 space-y-6">

                {/* Upload overlay */}
                {uploading && (
                  <div className="absolute inset-0 bg-white/60 backdrop-blur-[1px] z-10 flex flex-col items-center justify-center space-y-4 animate-in fade-in duration-300">
                    <div className="bg-white p-6 rounded-2xl shadow-xl flex flex-col items-center space-y-4 border border-army-olive/20">
                      <div className="relative">
                        <Activity className="h-12 w-12 text-army-olive animate-spin" />
                        <div className="absolute inset-0 flex items-center justify-center">
                          <Database className="h-5 w-5 text-army-olive" />
                        </div>
                      </div>
                      <div className="text-center">
                        <p className="font-bold text-army-forest text-lg">Injection in Progress</p>
                        <p className="text-sm text-muted-foreground">Please wait while we process your data…</p>
                      </div>
                      <div className="w-48 bg-muted rounded-full h-2 overflow-hidden">
                        <div
                          className="bg-army-olive h-full transition-all duration-300 ease-out"
                          style={{ width: `${uploadProgress}%` }}
                        />
                      </div>
                      <p className="text-xs font-mono text-army-olive font-bold">{uploadProgress}% Complete</p>
                    </div>
                  </div>
                )}

                {/* Drop zone */}
                <div
                  onDragOver={uploading ? undefined : onDragOver}
                  onDragLeave={uploading ? undefined : onDragLeave}
                  onDrop={uploading ? undefined : onDrop}
                  onClick={() => !uploading && fileInputRef.current?.click()}
                  className={`
                    relative group cursor-pointer border-2 border-dashed rounded-xl p-8 transition-all duration-300
                    ${isDragging ? 'border-army-olive bg-army-olive/10 scale-[1.01]' : 'border-border hover:border-army-olive/50 hover:bg-muted/50'}
                    ${uploading ? 'opacity-50 grayscale-[0.5]' : ''}
                  `}
                >
                  <input
                    type="file"
                    multiple
                    ref={fileInputRef}
                    onChange={onFileChange}
                    className="hidden"
                    accept=".xlsx,.xls"
                    disabled={uploading}
                  />
                  <div className="flex flex-col items-center text-center space-y-3">
                    <div className={`p-4 rounded-full transition-colors duration-300 ${isDragging ? 'bg-army-olive text-white' : 'bg-muted group-hover:bg-army-olive/10 group-hover:text-army-olive'}`}>
                      <ArrowUpCircle className={`h-10 w-10 ${isDragging ? 'animate-bounce' : ''}`} />
                    </div>
                    <div>
                      <p className="font-semibold text-lg">Click to upload or drag &amp; drop</p>
                      <p className="text-sm text-muted-foreground mt-1">Excel files (.xlsx, .xls) · Max 100 MB each</p>
                    </div>
                  </div>
                </div>

                {/* File list */}
                {files.length > 0 && (
                  <div className={`space-y-3 animate-in slide-in-from-top duration-300 ${uploading ? 'opacity-50' : ''}`}>
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-bold flex items-center gap-2">
                        <FileText className="h-4 w-4" />
                        Selected Files ({files.length})
                      </h3>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setFiles([])}
                        className="h-8 text-xs text-destructive hover:text-destructive hover:bg-destructive/10"
                        disabled={uploading}
                      >
                        Clear All
                      </Button>
                    </div>
                    <div className="max-h-[300px] overflow-y-auto space-y-2 pr-1 custom-scrollbar">
                      {files.map((file, index) => (
                        <div
                          key={`${file.name}-${index}`}
                          className="flex items-center justify-between p-3 rounded-lg border border-border/50 bg-background hover:border-army-olive/30 transition-colors"
                        >
                          <div className="flex items-center gap-3 truncate">
                            <div className="bg-green-100 p-2 rounded-md shrink-0">
                              <FileCheck className="h-4 w-4 text-green-600" />
                            </div>
                            <div className="truncate">
                              <p className="text-sm font-medium truncate max-w-[200px]">{file.name}</p>
                              <p className="text-[10px] text-muted-foreground">{(file.size / 1024).toFixed(1)} KB</p>
                            </div>
                          </div>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={(e) => { e.stopPropagation(); removeFile(index); }}
                            className="h-8 w-8 p-0 text-muted-foreground hover:text-destructive hover:bg-destructive/10 rounded-full shrink-0"
                            disabled={uploading}
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      ))}
                    </div>

                    <Button
                      onClick={handleUpload}
                      disabled={uploading}
                      className="w-full h-11 bg-army-olive hover:bg-army-forest text-white font-bold shadow-md hover:shadow-lg transition-all"
                    >
                      {uploading ? (
                        <span className="flex items-center gap-2">
                          <Activity className="h-4 w-4 animate-spin" />
                          Injection in Progress…
                        </span>
                      ) : (
                        <span className="flex items-center gap-2">
                          <Upload className="h-4 w-4" />
                          Ingest {files.length} {files.length === 1 ? 'File' : 'Files'}
                        </span>
                      )}
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Best practices */}
            <Card className="border-army-olive/20 bg-army-olive/5">
              <CardContent className="p-6">
                <h3 className="font-bold text-army-forest flex items-center gap-2 mb-4">
                  <CheckCircle2 className="h-5 w-5" />
                  Data Ingestion Best Practices
                </h3>
                <ul className="space-y-3 text-sm text-muted-foreground">
                  {[
                    'Column names must exactly match the schema below — spelling, casing, and underscores all matter.',
                    'Use YYYY-MM-DD for all date columns (admsn_date, dschrg_date). Other formats will be rejected.',
                    'Clean and normalise data before upload: remove duplicate rows, fix invalid values, and ensure consistent casing for categorical fields.',
                    'Datasets with fewer null values produce more accurate AI-generated insights. Fill in missing fields wherever possible.',
                    'For faster ingestion, upload smaller batches rather than one very large file.',
                  ].map((tip, i) => (
                    <li key={i} className="flex gap-2.5">
                      <Badge variant="secondary" className="bg-white h-5 w-5 p-0 flex items-center justify-center shrink-0 mt-0.5">
                        ✓
                      </Badge>
                      <span>{tip}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>

          {/* Right — Permissions */}
          <div className="lg:col-span-7">
            <div className="sticky top-8 space-y-6">
              <HospitalAdminPanel />
              <div className="p-6 bg-amber-50 border border-amber-200 rounded-xl flex gap-4">
                <div className="bg-amber-100 p-2 h-fit rounded-lg text-amber-600 shrink-0">
                  <AlertCircle className="h-6 w-6" />
                </div>
                <div className="space-y-1">
                  <h4 className="font-bold text-amber-900">Security Note</h4>
                  <p className="text-sm text-amber-800/80">
                    Changes to user permissions take effect immediately. Users will need to refresh their dashboard to see updated access status. Always verify identities before granting hospital-level access.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* ── Bottom Row: Schema Reference (full width) ───────────────────── */}
        <SchemaPanel />

      </div>
    </DashboardLayout>
  );
};

export default HospitalAdminPage;