"use client";
import React, { useState, useRef, useEffect } from "react";
import { Button } from "@/Components/UI/Button";
import { Card } from "@/Components/UI/Card";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import {
  CopyCheck,
  Copy,
  RotateCw,
  Upload,
  Download,
  X,
} from "lucide-react";
import { mltFile, mltText } from "@/lib/constants";
import ProcessingOverlay from "@/Components/UI/ProcessingOverlay";
import { clampTextInput, validateUploadLimit } from "@/lib/utilityHelpers";
import { toast } from "@/Hooks/useToast";

const languageOptions = [
  { code: "English", name: "English", flag: "🇺🇸" },
  { code: "Hindi", name: "Hindi", flag: "🇮🇳" },
  { code: "Urdu", name: "Urdu", flag: "🇮🇳" },
  { code: "Chinese", name: "Chinese", flag: "🇨🇳" },
  { code: "Tamil", name: "Tamil", flag: "🇮🇳" },
  { code: "Malayalam", name: "Malayalam", flag: "🇮🇳" },
  { code: "Marathi", name: "Marathi", flag: "🇮🇳" },
  { code: "Bengali", name: "Bengali", flag: "🇮🇳" },
  { code: "Telugu", name: "Telugu", flag: "🇮🇳" },
  { code: "Gujarati", name: "Gujarati", flag: "🇮🇳" },
  { code: "Kannada", name: "Kannada", flag: "🇮🇳" },
  { code: "Punjabi", name: "Punjabi", flag: "🇮🇳" },
];

const Translation = () => {
  const MAX_TEXT_CHARS = 6000;
  const MAX_FILE_BYTES = 30 * 1024 * 1024;
  const FILE_EXTENSIONS = [
    ".txt",
    ".pdf",
    ".doc",
    ".docx",
    ".csv",
    ".xls",
    ".xlsx",
    ".jpg",
    ".jpeg",
    ".png",
    ".tiff",
  ];
  const [targetLanguage, setTargetLanguage] = useState("English");
  const [sourceText, setSourceText] = useState("");
  const [translatedText, setTranslatedText] = useState("");
  const [isTranslating, setIsTranslating] = useState(false);
  const [copied, setCopied] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [isExtractingText, setIsExtractingText] = useState(false);
  const [pdfjsLib, setPdfjsLib] = useState<typeof import("pdfjs-dist") | null>(
    null
  );
  const [sourceLanguage, setsourceLanguage] = useState<string>("Auto Detect");

  // Initialize PDF.js only on client side
  useEffect(() => {
    const initPdfJs = async () => {
      try {
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
        setPdfjsLib(pdfjs);
      } catch (err: unknown) {
        console.error('Failed to initialize PDF.js', err);
      }
    };
    initPdfJs();
  }, []);

  const handleTranslate = async () => {
    if (!sourceText && !file) return;
    setIsTranslating(true);
    setTranslatedText("");

    try {
      const formData = new FormData();
      if (sourceLanguage !== "Auto-detect") {
        formData.append("src_lang", sourceLanguage);
      }

      formData.append("tgt_lang", targetLanguage);

      if (file) {
        formData.append("file", file);
        await sendToBackend(`${mltFile}`, formData);
      } else {
        formData.append("text", sourceText);
        await sendToBackend(`${mltText}`, formData);
      }
    } catch {
      setTranslatedText("Translation failed. Please try again.");
    } finally {
      setIsTranslating(false);
    }
  };

  const sendToBackend = async (url: string, formData: FormData) => {
    try {
      const res = await fetch(url, {
        method: "POST",
        body: formData,
        credentials: "include",
      });
      if (!res.ok) {
        throw new Error(`HTTP error! status: ${res.status}`);
      }
      const data = await res.json();
      setTranslatedText(data?.data?.translated_text || "No translation found.");
    } catch {
      setTranslatedText("Translation failed. Please try again.");
    }
  };

  // const switchLanguages = () => {
  //   setsourceLanguage(targetLanguage);
  //   setTargetLanguage(sourceLanguage);
  //   setSourceText(translatedText);
  //   setTranslatedText(sourceText);
  //   setFile(null);
  //   if (inputRef.current) {
  //     inputRef.current.value = '';
  //   }
  // };

  const copyToClipboard = () => {
    if (!translatedText) return;
    navigator.clipboard.writeText(translatedText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const getLanguageFlag = (code: string) => {
    return languageOptions.find((lang) => lang.code === code)?.flag || "🌐";
  };

  const extractTextFromPDF = async (file: File): Promise<string> => {
    if (!pdfjsLib) {
      throw new Error("PDF library not loaded yet");
    }

    try {
      const arrayBuffer = await file.arrayBuffer();
      const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
      let fullText = "";

      for (let i = 1; i <= pdf.numPages; i++) {
        const page = await pdf.getPage(i);
        const textContent = await page.getTextContent();
        const pageText = textContent.items
          .map((item) => ('str' in item ? item.str : ''))
          .join(" ");
        fullText += pageText + "\n\n";
      }

      return fullText.trim();
    } catch {
      throw new Error("Failed to extract text from PDF");
    }
  };

  const uploadDocument = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = e.target.files?.[0] || null;
    if (selectedFile) {
      const validation = validateUploadLimit(selectedFile, MAX_FILE_BYTES, FILE_EXTENSIONS);
      if (!validation.valid) {
        toast({
          title: "File upload not allowed",
          description: validation.error || "File upload not allowed.",
          variant: "destructive",
        });
        if (e.target) e.target.value = "";
        return;
      }
    }
    setFile(selectedFile);

    if (selectedFile) {
      setIsExtractingText(true);
      setSourceText("Extracting text from file...");

      try {
        if (
          selectedFile.type === "application/pdf" ||
          selectedFile.name.endsWith(".pdf")
        ) {
          if (!pdfjsLib) {
            setSourceText(
              "PDF library is loading, please try again in a moment..."
            );
            setIsExtractingText(false);
            return;
          }
          const extractedText = await extractTextFromPDF(selectedFile);
          setSourceText(extractedText);
        } else if (
          selectedFile.type.includes("text") ||
          selectedFile.name.endsWith(".txt")
        ) {
          const reader = new FileReader();
          reader.onload = (event) => {
            const content = event.target?.result as string;
            setSourceText(content);
            setIsExtractingText(false);
          };
          reader.onerror = () => {
            setSourceText("Error reading file content");
            setIsExtractingText(false);
          };
          reader.readAsText(selectedFile);
          return;
        } else {
          setSourceText(`Translating from ${selectedFile.name}`);
        }
      } catch {
        setSourceText(`Translating from ${selectedFile.name}`);
      } finally {
        setIsExtractingText(false);
      }
    }
  };

  const removeFile = () => {
    setFile(null);
    setSourceText("");
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  const downloadTranslatedText = () => {
    if (!translatedText) return;
    const blob = new Blob([translatedText], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "translated.txt";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <DashboardLayout
      title="अनुवादक"
      description="Translate content between multiple languages with high accuracy"
    >
      <ProcessingOverlay
        isVisible={isTranslating || isExtractingText}
        title={isExtractingText ? "Extracting Text" : "Translating"}
        description={
          isExtractingText
            ? "Extracting text from your document..."
            : "Converting your text to the target language..."
        }
      />
      <div className="mb-8 mt-12">
        <Card className="p-6">
          <div className="flex flex-col sm:flex-row gap-4 mb-6">
            <div className="flex-1">
              <label className="block text-sm font-medium mb-2">
                Translate from:
              </label>
              <select
                className="w-full p-2 border border-input bg-background 
  dark:bg-army-forest/20 text-foreground rounded-lg focus:ring-2 focus:ring-army-olive 
  focus:border-army-olive"
                value={sourceLanguage}
                onChange={(e) => setsourceLanguage(e.target.value)}
              >
                {/* Auto-detect option */}
                <option value="Auto-detect">🌐 Auto-detect</option>

                {/* All language options */}
                {languageOptions.map((lang) => (
                  <option key={`source-${lang.code}`} value={lang.code}>
                    {lang.flag} {lang.name}
                  </option>
                ))}
              </select>
            </div>

            {/* <div className="flex items-center justify-center">
              <Button
                variant="outline"
                size="icon"
                onClick={switchLanguages}
                className="rounded-full h-10 w-10"
              >
                <ArrowLeftRight size={18} />
              </Button>
            </div> */}

            <div className="flex-1">
              <label className="block text-sm font-medium mb-2">
                Translate to:
              </label>
              <select
                className="w-full p-2 border border-input bg-background dark:bg-army-forest/20 text-foreground rounded-lg focus:ring-2 focus:ring-army-olive focus:border-army-olive"
                value={targetLanguage}
                onChange={(e) => setTargetLanguage(e.target.value)}
              >
                {languageOptions.map((lang) => (
                  <option key={`target-${lang.code}`} value={lang.code}>
                    {lang.flag} {lang.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="block text-sm font-medium">
                  {/* {getLanguageFlag(sourceLanguage)}  */}
                  Source{" "}
                  <span className="text-muted-foreground text-xs">
                    (Supported Languages: English, Hindi, Urdu, Chinese and
                    Indian native languages)
                  </span>
                </label>
                <div className="text-xs text-muted-foreground">
                  {sourceText.length}/{MAX_TEXT_CHARS}
                </div>
              </div>
              <textarea
                className="w-full p-4 h-[55dvh] max-h-[55dvh] overflow-y-auto border border-input bg-background dark:bg-army-forest/20 text-foreground rounded-lg focus:ring-2 focus:ring-army-olive focus:border-army-olive placeholder:text-muted-foreground"
                placeholder="Enter text to translate..."
                value={sourceText}
                onChange={(e) => setSourceText(clampTextInput(e.target.value, MAX_TEXT_CHARS))}
                readOnly={!!file}
                maxLength={MAX_TEXT_CHARS}
              ></textarea>
              <input
                type="file"
                accept="text/plain, .doc, .docx, .pdf, .txt, .csv, .xls, .xlsx, .jpg, .jpeg, .png, .tiff"
                onChange={uploadDocument}
                multiple={false}
                className="hidden"
                id="audio-upload"
                ref={inputRef}
              />
              <div className="flex justify-between items-center mt-2">
                <div className="flex items-center gap-2 flex-1">
                  <Button
                    variant="outline"
                    size="sm"
                    className="text-xs"
                    onClick={() => inputRef.current?.click()}
                  >
                    <Upload size={14} className="mr-1" /> Upload Document
                  </Button>
                  <span className="text-xs text-muted-foreground">Max 30MB</span>
                  {file && (
                    <div className="bg-secondary/50 p-2 rounded text-xs flex items-center gap-2">
                      <span className="max-w-[200px] truncate">
                        {file.name}
                      </span>
                      <X
                        onClick={removeFile}
                        className="cursor-pointer text-red-500 flex-shrink-0"
                        size={16}
                      />
                    </div>
                  )}
                </div>
                <Button
                  onClick={handleTranslate}
                  disabled={(!sourceText && !file) || isTranslating}
                >
                  {isTranslating ? (
                    <>
                      <RotateCw size={16} className="mr-2 animate-spin" />
                      Translating...
                    </>
                  ) : (
                    "Translate"
                  )}
                </Button>
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="block text-sm font-medium">
                  {getLanguageFlag(targetLanguage)} Translated Text
                </label>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-6 text-xs"
                  onClick={copyToClipboard}
                  disabled={!translatedText}
                >
                  {copied ? (
                    <>
                      <CopyCheck size={14} className="mr-1" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy size={14} className="mr-1" /> Copy
                    </>
                  )}
                </Button>
              </div>
              <div
                className={`w-full h-[55dvh] max-h-[55dvh] p-4 border rounded-lg bg-secondary/30 overflow-y-auto${
                  !translatedText && !isTranslating
                    ? "flex items-center justify-center text-muted-foreground"
                    : ""
                }`}
              >
                {isTranslating
                  ? "Translating..."
                  : translatedText || "Translation will appear here..."}
              </div>
              <div className="flex justify-end mt-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!translatedText || isTranslating}
                  onClick={downloadTranslatedText}
                >
                  <Download size={14} className="mr-1" /> Download
                </Button>
              </div>
            </div>
          </div>
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default Translation;
