import React from 'react';
import { Check} from 'lucide-react';

interface StepperLoaderProps {
  currentStep: number;
  steps: {
    id: number;
    title: string;
    description: string;
    icon: React.ReactNode;
  }[];
}

const StepperLoader: React.FC<StepperLoaderProps> = ({ currentStep, steps }) => {
  return (
    <div className="w-full max-w-md mx-auto">
      <div className="space-y-6">
        {steps.map((step) => {
          const isActive = currentStep === step.id;
          const isCompleted = currentStep > step.id;
          const isUpcoming = currentStep < step.id;

          return (
            <div key={step.id} className="flex items-center space-x-4">
              {/* Step Icon */}
              <div
                className={`
                  flex items-center justify-center w-12 h-12 rounded-full border-2 transition-all duration-300
                  ${
                    isCompleted
                      ? 'bg-green-500 border-green-500'
                      : isActive
                      ? 'bg-army-olive border-army-olive animate-pulse'
                      : 'bg-gray-200 border-gray-300'
                  }
                `}
              >
                {isCompleted ? (
                  <Check className="w-6 h-6 text-white" />
                ) : (
                  <div
                    className={`
                      ${
                        isActive
                          ? 'text-white'
                          : isUpcoming
                          ? 'text-gray-400'
                          : 'text-gray-500'
                      }
                    `}
                  >
                    {step.icon}
                  </div>
                )}
              </div>

              {/* Step Content */}
              <div className="flex-1">
                <h3
                  className={`
                    text-lg font-semibold transition-colors duration-300
                    ${
                      isActive
                        ? 'text-army-olive'
                        : isCompleted
                        ? 'text-green-600'
                        : 'text-gray-400'
                    }
                  `}
                >
                  {step.title}
                </h3>
                <p
                  className={`
                    text-sm transition-colors duration-300
                    ${
                      isActive || isCompleted ? 'text-gray-600' : 'text-gray-400'
                    }
                  `}
                >
                  {step.description}
                </p>
              </div>

              {/* Loading Spinner for Active Step */}
              {isActive && (
                <div className="w-6 h-6">
                  <div className="w-6 h-6 border-2 border-army-olive border-t-transparent rounded-full animate-spin"></div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default StepperLoader;
