import React from 'react';
import { Upload, FileText, MessageSquare } from 'lucide-react';
import StepperLoader from './StepperLoader';

interface UploadOverlayProps {
  isVisible: boolean;
  currentStep: number;
  fileName?: string;
}

const UploadOverlay: React.FC<UploadOverlayProps> = ({ isVisible, currentStep, fileName }) => {
  const uploadSteps = [
    {
      id: 1,
      title: 'Processing File',
      description: fileName ? `Uploading ${fileName}...` : 'Your file is being uploaded',
      icon: <Upload className="w-6 h-6" />,
    },
    {
      id: 2,
      title: 'Analyzing Document',
      description: 'File is being processed and analyzed',
      icon: <FileText className="w-6 h-6" />,
    },
    {
      id: 3,
      title: 'Generating Synopsis',
      description: 'Creating an AI-generated synopsis of your document',
      icon: <MessageSquare className="w-6 h-6" />,
    },
  ];

  if (!isVisible) return null;

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-2xl p-8 mx-4 max-w-lg w-full">
        <div className="text-center mb-8">
          <h2 className="text-2xl font-bold text-gray-800 mb-2">Processing Document</h2>
          <p className="text-gray-600">Please wait while we upload and process your document...</p>
        </div>

        <StepperLoader currentStep={currentStep} steps={uploadSteps} />

        <div className="mt-8 text-center">
          <div className="inline-flex items-center px-4 py-2 bg-gray-100 rounded-full">
            <div className="w-3 h-3 bg-army-olive rounded-full animate-pulse mr-2"></div>
            <span className="text-sm text-gray-600 font-medium">Processing...</span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default UploadOverlay;
