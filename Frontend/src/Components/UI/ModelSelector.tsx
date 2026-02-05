"use client";

import React, { useEffect, useState } from "react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "./Selects";
import { LLMModel } from "@/lib/stores/chatStore";

interface ModelSelectorProps {
  selectedModel: LLMModel | null;
  availableModels: LLMModel[];
  onModelChange: (model: LLMModel) => void;
  disabled?: boolean;
  showLabel?: boolean;
}

const ModelSelector: React.FC<ModelSelectorProps> = ({
  selectedModel,
  availableModels,
  onModelChange,
  disabled = false,
  showLabel = true,
}) => {
  const [models] = useState<LLMModel[]>([]);
  const [selectedValue, setSelectedValue] = useState<string>("");

  useEffect(() => {
    setSelectedValue(selectedModel?.id ?? "");
  }, [selectedModel]);

  const modelsToDisplay = models.length > 0 ? models : availableModels;

  return (
    <div className="flex items-center gap-1">
      {showLabel && (
        <label className="text-md font-medium text-foreground whitespace-nowrap">
          AI Model-
        </label>
      )}
      <Select
        value={selectedValue}
        onValueChange={(value) => {
          setSelectedValue(value);
          const selectedModelObj = modelsToDisplay.find(
            (model) => model.id === value
          );
          if (selectedModelObj) {
            onModelChange(selectedModelObj);
          }
        }}
        disabled={disabled || modelsToDisplay.length === 0}
      >
        {/*   ${modelsToDisplay.find((m) => m.id === selectedValue)?.name} -  */}
        <SelectTrigger className="h-12 border-2 border-gray-300 dark:border-border rounded-xl flex-1">
          <SelectValue placeholder="Select a model">
            {selectedValue
              ? `
            ${modelsToDisplay.find((m) => m.id === selectedValue)?.name} -
              ${
                  modelsToDisplay.find((m) => m.id === selectedValue)
                    ?.description
                }`
              : "Select a model"}
          </SelectValue>
        </SelectTrigger>

        <SelectContent>
          {modelsToDisplay.map((model) => (
            <SelectItem key={model.id} value={model.id}>
              <div className="flex flex-col gap-1">
                {/* <span className="font-medium">{model.name || model.id}</span> */}
                {model.description && (
                  <span className="text-md text-muted-foreground space-y-2">
                 {model.name} -
                 {model.description}
                  </span>
                )}
              </div>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
};

export default ModelSelector;
