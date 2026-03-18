"use client";
import React, { useRef, useState, useEffect } from "react";
import { Button } from "@/Components/UI/Button";
import { Card } from "@/Components/UI/Card";
import { Mic, Upload, Copy, Download, Trash, Captions } from "lucide-react";
import DashboardLayout from "@/Components/Layout/DashboardLayout";
import axios from "axios";
import { voiceToText } from "@/lib/constants";
import ProcessingOverlay from "@/Components/UI/ProcessingOverlay";

const VoiceToText = () => {
  const [transcribedText, setTranscribedText] = useState("");
  const [isProcessing, setIsProcessing] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);

  const inputRef = useRef<HTMLInputElement>(null);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setSelectedFile(file);
    }
  };

  const copyToClipboard = () => {
    navigator.clipboard.writeText(transcribedText);
  };

  const handleDrop = (e: React.DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    e.stopPropagation();
    const file = e.dataTransfer.files?.[0];
    if (file) {
      setSelectedFile(file);
    }
  };

  const sendToBackend = async (file: File) => {
    setIsProcessing(true);
    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await axios.post(`${voiceToText}`, formData, {
        headers: {
          "Content-Type": "multipart/form-data",
        },
        withCredentials: true,
      });
      setTranscribedText(response?.data?.data?.text);
    } catch (err: unknown) {
      console.error('Voice-to-text transcription failed', err);
    } finally {
      setIsProcessing(false);
    }
  };

  const downloadTranscription = () => {
    if (!transcribedText) return;
    const blob = new Blob([transcribedText], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "transcription.txt";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  useEffect(() => {
    const preventDefault = (e: DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
    };

    window.addEventListener("dragover", preventDefault);
    window.addEventListener("drop", preventDefault);

    return () => {
      window.removeEventListener("dragover", preventDefault);
      window.removeEventListener("drop", preventDefault);
    };
  }, []);

  useEffect(() => {
    if (selectedFile) {
      const url = URL.createObjectURL(selectedFile);
      setAudioUrl(url);
      return () => URL.revokeObjectURL(url);
    }
    setAudioUrl(null);
  }, [selectedFile]);

  return (
    <DashboardLayout
      title="लेखक"
      description="Transcribe audio recordings and voice notes into written text"
    >
      <ProcessingOverlay
        isVisible={isProcessing}
        title="Transcribing Audio"
        description="Converting your audio into text. This may take a few moments..."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-12  lg:gap-8 mt-8 min-h-[80dvh] items-stretch ">
        <Card className="p-6 shadow-lg rounded-xl h-full lg:col-span-1">
          <h2 className="font-bold text-lg mb-4">
            Upload Audio File
            <span className="text-xs text-muted-foreground pl-2">
              (Supported Languages: Hindi, English)
            </span>
          </h2>
          <div className="border-2 border-dashed border-gray-300 dark:border-army-olive/40 rounded-lg p-6 text-center">
            <input
              type="file"
              accept="audio/*"
              onChange={handleFileUpload}
              className="hidden"
              id="audio-upload"
              ref={inputRef}
            />

            <label
              htmlFor="audio-upload"
              className="cursor-pointer"
              onDrop={handleDrop}
              onDragOver={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
            >
              <Upload
                size={36}
                className="mx-auto text-muted-foreground mb-3"
              />
              <p className="mb-2 font-medium">
                Drag and drop your audio file here
              </p>
              <p className="text-sm text-muted-foreground mb-4">
                or click to browse
              </p>
              <Button
                variant="outline"
                type="button"
                onClick={() => inputRef.current?.click()}
              >
                Select Audio File
              </Button>
            </label>

            {selectedFile && (
              <div className="mt-4 text-sm flex flex-col items-center gap-4 w-full">
                <div>
                  Selected file:{" "}
                  <span className="font-medium">{selectedFile.name}</span>
                </div>
                {audioUrl && (
                  <audio controls src={audioUrl} className="w-full" />
                )}
                <div>
                  <Button
                    variant={"secondary"}
                    type="button"
                    size={"sm"}
                    className="w-fit mr-2"
                    onClick={() => setSelectedFile(null)}
                  >
                    Deselect File
                    <Trash />
                  </Button>

                  <Button
                    // variant={'outline'}
                    type="button"
                    size={"sm"}
                    className="w-fit"
                    onClick={() => sendToBackend(selectedFile)}
                  >
                    Transcribe
                    <Captions />
                  </Button>
                </div>
              </div>
            )}
          </div>
        </Card>

        <Card className="p-6 shadow-lg rounded-xl h-full lg:col-span-2 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-black text-lg">Transcription</h2>
            {transcribedText && (
              <div className="flex space-x-2">
                <Button variant="outline" size="sm" onClick={copyToClipboard}>
                  <Copy size={14} className="mr-1" /> Copy
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={downloadTranscription}
                >
                  <Download size={14} className="mr-1" /> Download
                </Button>
              </div>
            )}
          </div>

          {isProcessing ? (
            <div className="flex items-center justify-center min-h-[20rem]">
              <div className="text-center">
                <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-army-olive mx-auto mb-4"></div>
                <p className="text-muted-foreground">Processing audio...</p>
              </div>
            </div>
          ) : transcribedText ? (
            <div className="bg-transparent rounded-lg p-4 flex-1 min-h-[24rem] max-h-[70vh] overflow-y-auto">
              <p>{transcribedText}</p>
            </div>
          ) : (
            <div className="flex items-center justify-center flex-1 min-h-[24rem] border border-dashed border-gray-300 dark:border-army-olive/40 rounded-lg">
              <div className="text-center">
                <Mic size={36} className="mx-auto text-muted-foreground mb-3" />
                <p className="text-muted-foreground">
                  Upload audio to see the transcription
                </p>
              </div>
            </div>
          )}
        </Card>
      </div>
    </DashboardLayout>
  );
};

export default VoiceToText;
