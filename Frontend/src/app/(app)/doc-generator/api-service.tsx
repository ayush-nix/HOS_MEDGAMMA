import axios from "axios";

interface GenerateDocumentOptions {
  baseUrl: string;          // API base URL
  setIsGenerating: (loading: boolean) => void; // State handler for loader
  template?: string;        // Optional template
  prompt: string;           // Prompt text
  wordLimit?: number;       // Word limit (optional)
  file?: File | null;       // Optional file
  responseType?: "blob" | "json" | "text"; // Response type
  fields: object,
  onComplete?: (data: any) => void; // eslint-disable-line @typescript-eslint/no-explicit-any
  getFile?: (data: any) => void; // eslint-disable-line @typescript-eslint/no-explicit-any

}

export const generateDocumentApi = async ({
  baseUrl,
  setIsGenerating,
  template = "",
  prompt,
  wordLimit = 500,
  file = null,
  responseType = "blob",
  fields = {},
  onComplete,
  getFile
}: GenerateDocumentOptions) => {
  setIsGenerating(true);

  try {
    // Build URL dynamically
    let URL = baseUrl;
    if (template) {
      URL += `/${template}`;
    }
    // Prepare form data
    const formData = new FormData();
    formData.append("prompt", prompt);
    formData.append("word_limit", wordLimit.toString());


    if (file) {
      formData.append("files", file);
    }
    let response;
    if (Object.keys(fields) && template) {
      formData.append("fields", JSON.stringify(fields));
      response = await axios.post(URL, fields, { responseType, withCredentials: true });

    }
    else {
      // API call
      response = await axios.post(URL, formData, { responseType, withCredentials: true });
      setIsGenerating(false)

    }
    // Handle response based on type
    if (responseType === "blob") {
      const blob = new Blob([response.data]);
      // Try to read filename from headers if available
      const contentDisposition = response.headers["content-disposition"];
      const fileName = contentDisposition?.split("filename=")[1].replace(/"/g, "");
      const fileFromResponse = new File([blob], `${fileName}`, {
        type: "application/pdf",
      });
      onComplete?.(blob);
      getFile?.(fileFromResponse);
    } else {
      onComplete?.(response.data);
    }
  } catch (err: unknown) {
    console.error('Document generation failed', err);
  } finally {
    setIsGenerating(false);
  }
};
