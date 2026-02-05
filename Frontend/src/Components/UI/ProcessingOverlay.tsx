import React from 'react';

interface ProcessingOverlayProps {
  isVisible: boolean;
  title?: string;
  description?: string;
}

const ProcessingOverlay: React.FC<ProcessingOverlayProps> = ({
  isVisible,
  title = 'Processing',
  description = 'Please wait while we process your request...',
}) => {
  if (!isVisible) return null;

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50">
      <div className="bg-white dark:bg-army-forest rounded-lg shadow-2xl p-8 mx-4 max-w-md w-full border border-gray-200 dark:border-army-olive/30">
        <div className="text-center space-y-6">
          <div className="flex justify-center">
            <div className="relative">
              <div className="w-16 h-16 border-4 border-gray-200 dark:border-army-olive/20 rounded-full"></div>
              <div className="absolute top-0 left-0 w-16 h-16 border-4 border-army-olive dark:border-army-arcade-yellow border-t-transparent rounded-full animate-spin"></div>
              {/* <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2">
              </div> */}
            </div>
          </div>

          <div>
            <h2 className="text-2xl font-bold text-gray-800 dark:text-white mb-2">{title}</h2>
            <p className="text-gray-600 dark:text-gray-300">{description}</p>
          </div>

          <div className="inline-flex items-center px-4 py-2 bg-gray-100 dark:bg-army-olive/20 rounded-full">
            <div className="w-2 h-2 bg-army-olive dark:bg-army-arcade-yellow rounded-full animate-pulse mr-2"></div>
            <div className="w-2 h-2 bg-army-olive dark:bg-army-arcade-yellow rounded-full animate-pulse mr-2 animation-delay-200"></div>
            <div className="w-2 h-2 bg-army-olive dark:bg-army-arcade-yellow rounded-full animate-pulse animation-delay-400"></div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ProcessingOverlay;
