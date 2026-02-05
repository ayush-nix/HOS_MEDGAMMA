import React, { useState, useEffect } from "react";
import { Document_Fields, requiredFields } from "../../app/(app)/doc-generator/constants";
import { Label } from "@/Components/UI/Label";
import { Textarea } from "@/Components/UI/TextArea";
import { Input } from "@/Components/UI/Input";
import { MultiValueInput } from "@/Components/UI/DynamicInput";
import { Button } from "@/Components/UI/Button";
import SparkleLoader from "@/Components/UI/SparkleLoader";
import { Sparkles } from "lucide-react";

type FieldType =
    | "str"
    | "Optional[str]"
    | "Optional[int]"
    | "int"
    | "float"
    | "bool"
    | "List[str]"
    | "date";

const formatHeading = (text: string) =>
    text.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());

type FormKey = keyof typeof Document_Fields;

interface DynamicFormProps {
    formKey: FormKey;
    updatedFields?: (data: unknown, active: boolean) => void;
    generateDocument: (fields: object) => void;
    isGenerating: boolean,
    selectedTemplate: string

}

export const DynamicForm: React.FC<DynamicFormProps> = ({
    formKey,
    updatedFields,
    generateDocument,
    isGenerating,
    selectedTemplate
}) => {
    const schema = formKey ? Document_Fields[formKey] : {};

    // ✅ generate empty structure based on schema
    const generateInitialState = (schema: object) => {
        const obj: any = {}; // eslint-disable-line @typescript-eslint/no-explicit-any
        for (const [key, type] of Object.entries(schema)) {
            if (typeof type === "object" && !Array.isArray(type)) {
                obj[key] = generateInitialState(type);
            } else {
                if (type === "bool") obj[key] = false;
                else if (type === "List[str]") obj[key] = [];
                else obj[key] = "";
            }
        }
        return obj;
    };

    // Initialize from localStorage
    const [formData, setFormData] = useState(() => {
        const saved = sessionStorage.getItem("formData");
        if (saved) return JSON.parse(saved);
        const allForms: any = {}; // eslint-disable-line @typescript-eslint/no-explicit-any
        for (const key of Object.keys(Document_Fields) as FormKey[]) {
            allForms[key] = generateInitialState(Document_Fields[key]);
        }
        return allForms;
    });
    useEffect(() => {
        sessionStorage.setItem("formData", JSON.stringify(formData));
    }, [formData]);
    const handleChange = (path: string, value: unknown) => {
        const keys = path.split(".");
        setFormData((prev: any) => { // eslint-disable-line @typescript-eslint/no-explicit-any
            const newData = structuredClone(prev);
            let obj: any = newData[formKey];    // eslint-disable-line @typescript-eslint/no-explicit-any
            for (let i = 0; i < keys.length - 1; i++) {
                obj = obj[keys[i]];
            }
            obj[keys[keys.length - 1]] = value; 
            return newData;
        });
    };

    const renderField = (
        fieldPath: string,
        type: FieldType,
        isOptional: boolean
    ) => {
        const extractedlabel = formatHeading(fieldPath.split(".").slice(-1)[0]);
        const keys = fieldPath.split(".");
        let value: any = formData[formKey]; // eslint-disable-line @typescript-eslint/no-explicit-any
        for (const k of keys) {
            value = value?.[k];
        }

        const label = (
            <>
                {extractedlabel}
                {isOptional ? (
                    <span className="text-gray-500"> (Optional)</span>
                ) : (
                    <span className="text-red-500"> *</span>
                )}
            </>
        );

        if (type === "bool") {
            return (
                <div key={fieldPath} className="mb-4 flex items-center">
                    <Label>{label}</Label>
                    <input
                        type="checkbox"
                        checked={!!value}
                        onChange={(e) => handleChange(fieldPath, e.target.checked)}
                        className="ml-2"
                    />
                </div>
            );
        }

        if (type === "date") {
            return (
                <div key={fieldPath} className="mb-4 flex items-center">
                    <Label>{label}</Label>
                    <Input
                        type="date"
                        value={value}
                        onChange={(e) => handleChange(fieldPath, e.target.value)}
                        className="cursor-pointer ml-2 w-1/4 p-2"
                    />
                </div>
            );
        }

        if (type === "List[str]") {
            return (
                <div key={fieldPath} className="mb-4 flex items-center">
                    <Label className="mr-2">{label}</Label>
                    <MultiValueInput
                        placeholder="Enter option"
                        onValuesChange={(values) => handleChange(fieldPath, values)}
                    />
                </div>
            );
        }


        if (type === "float" || type === "int" || type === "Optional[int]") {
            return (
                <div key={fieldPath} className="mb-4 flex items-center">
                    <Label>{label}</Label>
                    <Input
                        type="number"
                        value={value}
                        onChange={(e) => handleChange(fieldPath, e.target.value)}
                        className="cursor-pointer ml-2 w-1/4 p-2"
                        min={0}
                    />
                </div>
            );
        }
        return (
            <div key={fieldPath} className="mb-4">
                <Label>{label}</Label>
                <Textarea
                    placeholder={`Mention ${extractedlabel}`}
                    value={value}
                    onChange={(e) => handleChange(fieldPath, e.target.value)}
                    rows={4}
                />
            </div>
        );
    };

    const handleSubmit = (e: React.FormEvent) => {
        e.preventDefault();
        updatedFields?.(formData, true);
        generateDocument(formData[formKey]);
    };

    const isFormInvalid = selectedTemplate != '' && requiredFields[formKey].some((fieldPath) => {
        const keys = fieldPath.split(".");
        let value: any = formData[formKey]; // eslint-disable-line @typescript-eslint/no-explicit-any
        for (const k of keys) {
            value = value?.[k];
        }
        return value === "" || value === undefined || value === null;
    });

    return (
        <div className="relative max-w-2xl">
            {selectedTemplate && (<div className="max-h-[38vh] overflow-y-auto pr-2 mb-5">

                <form onSubmit={handleSubmit}>
                    <>
                        {/* <h2 className="text-xl font-bold mb-4">{formatHeading(formKey)}</h2> */}
                        {Object.entries(schema).map(([key, value]) => {
                            if (typeof value === "object" && !Array.isArray(value)) {
                                return (
                                    <div key={key} className="mb-6">
                                        <h3 className="text-md font-bold mb-2">
                                            {formatHeading(key)}
                                        </h3>
                                        {value && Object.entries(value).map(([subKey, subType]) => {
                                            const optional = (subType as string).startsWith("Optional");
                                            return renderField(`${key}.${subKey}`, subType as FieldType, optional);
                                        })}
                                    </div>
                                );
                            } else {
                                const optional = (value as string).startsWith("Optional");
                                return renderField(key, value as FieldType, optional);
                            }
                        })}
                    </>

                </form>
            </div>)}
            {/* Sticky button inside main div */}
            <div className="sticky bottom-0 bg-white flex justify-center w-full">
                <Button
                    disabled={isFormInvalid || selectedTemplate == ''}
                    className="w-[37vw] shadow-md"
                    size="lg"
                    onClick={handleSubmit}
                >
                    {isGenerating ? (
                        <SparkleLoader
                            size={18}
                            colors={["text-white-500", "text-white-500", "text-white-500"]}
                            delays={[0, 400, 800]}
                        />
                    ) : (
                        <>
                            <Sparkles className="h-4 w-4 mr-2" /> Generate Document
                        </>
                    )}
                </Button>
            </div>
        </div>

    );
};
