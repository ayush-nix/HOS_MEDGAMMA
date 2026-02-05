import React, { useState, useEffect } from 'react';
import { Button } from './Button';
import { Card } from './Card';
import { Textarea } from './TextArea';
import { Edit3, RotateCcw, Check, X, Trash2 } from 'lucide-react';
import { slideData, TableData } from '@/app/(app)/presentation-generator/page';

interface SlideEditorProps {
  slide: slideData;
  onUpdate: (slide: slideData) => void;
  onRegenerate: (slideId: number, title: string, content: string[], prompt: string, numBullets: number) => void;
  onDelete: (slideId: number) => void;
  isRegenerating?: boolean;
}

const SlideEditor: React.FC<SlideEditorProps> = ({
  slide,
  onUpdate,
  onRegenerate,
  onDelete,
  isRegenerating = false,
}) => {
  const [isEditing, setIsEditing] = useState(false);
  const [editedHeading, setEditedHeading] = useState(slide.title || '');
  const [editedBulletPoints, setEditedBulletPoints] = useState((slide.bullets || []).join('\n'));
  const [editedTable, setEditedTable] = useState<TableData | undefined>(slide.table);
  const [showPromptInput, setShowPromptInput] = useState(false);
  const [promptText, setPromptText] = useState('');
  const [numBullets, setNumBullets] = useState<number>(slide.bullets?.length || 5);

  // Sync state when slide prop changes
  useEffect(() => {
    setEditedHeading(slide.title || '');
    setEditedBulletPoints((slide.bullets || []).join('\n'));
    setEditedTable(slide.table);
    setNumBullets(slide.bullets?.length || 5);
  }, [slide]);

  const handleSave = () => {
    const updatedSlide: slideData = {
      ...slide,
      title: editedHeading,
      bullets: slide.type === 'table' ? [] : editedBulletPoints.split('\n').filter((point) => point.trim()),
      table: slide.type === 'table' ? editedTable : undefined,
    };
    onUpdate(updatedSlide);
    setIsEditing(false);
  };

  const handleCancel = () => {
    setEditedHeading(slide.title || '');
    setEditedBulletPoints((slide.bullets || []).join('\n'));
    setEditedTable(slide.table);
    setIsEditing(false);
  };

  const handleTableCellChange = (rowIndex: number, cellIndex: number, value: string) => {
    if (!editedTable) return;
    const newRows = [...editedTable.rows];
    newRows[rowIndex] = [...newRows[rowIndex]];
    newRows[rowIndex][cellIndex] = value;
    setEditedTable({ ...editedTable, rows: newRows });
  };

  const handleTableHeaderChange = (headerIndex: number, value: string) => {
    if (!editedTable) return;
    const newHeaders = [...editedTable.headers];
    newHeaders[headerIndex] = value;
    setEditedTable({ ...editedTable, headers: newHeaders });
  };

  return (
    <Card className="p-4 hover:shadow-md transition-shadow">
      <div className="flex justify-between items-start mb-3">
        <h3 className="text-lg font-medium text-primary">Slide {slide.slide}</h3>
        <div className="flex gap-2">
          {!isEditing && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setIsEditing(true)}
                disabled={isRegenerating}
              >
                <Edit3 className="h-4 w-4 mr-1" />
                Edit
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowPromptInput(true)}
                disabled={isRegenerating}
              >
                {isRegenerating ? (
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-primary"></div>
                ) : (
                  <RotateCcw className="h-4 w-4 mr-1" />
                )}
                Regenerate
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => onDelete(slide.slide)}
                disabled={isRegenerating}
                className="text-destructive hover:text-destructive"
              >
                <Trash2 className="h-4 w-4 mr-1" />
                Delete
              </Button>
            </>
          )}
          {isEditing && (
            <>
              <Button variant="outline" size="sm" onClick={handleSave}>
                <Check className="h-4 w-4 mr-1" />
                Save
              </Button>
              <Button variant="outline" size="sm" onClick={handleCancel}>
                <X className="h-4 w-4 mr-1" />
                Cancel
              </Button>
            </>
          )}
        </div>
      </div>

      {showPromptInput && !isEditing && (
        <div className="mt-4 p-3 border rounded bg-muted">
          <label className="block text-sm font-medium mb-1">Prompt for this slide</label>
          <Textarea
            value={promptText}
            onChange={(e) => setPromptText(e.target.value)}
            className="min-h-[60px] mb-2"
            placeholder="Enter prompt to regenerate this slide..."
            autoFocus
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-2">
            <div>
              <label className="block text-sm font-medium mb-1">Number of bullet points you want to generate</label>
              <input
                type="number"
                min={1}
                max={8}
                value={numBullets}
                onChange={(e) => setNumBullets(parseInt(e.target.value) || 1)}
                className="w-[10dvw] border rounded-md px-3 py-2 bg-background"
              />
            </div>
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              onClick={() => {
                onRegenerate(slide.slide, editedHeading, editedBulletPoints.split('\n').filter((point) => point.trim()), promptText, numBullets);
                setShowPromptInput(false);
                setPromptText('');
              }}
              disabled={isRegenerating || !promptText.trim()}
            >
              Submit
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setShowPromptInput(false);
                setPromptText('');
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}

      {isEditing ? (
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium mb-1">Heading</label>
            <Textarea
              value={editedHeading}
              onChange={(e) => setEditedHeading(e.target.value)}
              className="min-h-[60px]"
              placeholder="Enter slide heading..."
            />
          </div>
          {slide.type === 'table' && editedTable ? (
            <div>
              <label className="block text-sm font-medium mb-1">Table Content</label>
              <div className="overflow-x-auto border rounded-md">
                <table className="w-full">
                  <thead>
                    <tr className="bg-muted">
                      {editedTable.headers.map((header, index) => (
                        <th key={index} className="p-2 border-b border-r last:border-r-0">
                          <input
                            type="text"
                            value={header}
                            onChange={(e) => handleTableHeaderChange(index, e.target.value)}
                            className="w-full bg-transparent font-bold text-sm px-1 py-0.5 border rounded focus:outline-none focus:ring-1 focus:ring-primary"
                          />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {editedTable.rows.map((row, rowIndex) => (
                      <tr key={rowIndex} className="border-b last:border-b-0">
                        {row.map((cell, cellIndex) => (
                          <td key={cellIndex} className="p-2 border-r last:border-r-0">
                            <input
                              type="text"
                              value={cell}
                              onChange={(e) => handleTableCellChange(rowIndex, cellIndex, e.target.value)}
                              className="w-full bg-transparent text-sm px-1 py-0.5 border rounded focus:outline-none focus:ring-1 focus:ring-primary"
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-muted-foreground mt-1">
                Click on any cell to edit its content
              </p>
            </div>
          ) : (
            <div>
              <label className="block text-sm font-medium mb-1">Bullet Points</label>
              <Textarea
                value={editedBulletPoints}
                onChange={(e) => setEditedBulletPoints(e.target.value)}
                className="min-h-[120px]"
                placeholder="Enter bullet points (one per line)..."
              />
              <p className="text-xs text-muted-foreground mt-1">
                Enter each bullet point on a new line
              </p>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <h4 className="font-semibold text-foreground">{slide.title}</h4>
          {slide.type === 'table' && slide.table ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse border border-border rounded-md">
                <thead>
                  <tr className="bg-muted">
                    {slide.table.headers.map((header, index) => (
                      <th
                        key={index}
                        className="border border-border px-4 py-2 text-left text-sm font-bold text-foreground"
                      >
                        {header}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {slide.table.rows.map((row, rowIndex) => (
                    <tr key={rowIndex} className="hover:bg-muted/50 transition-colors">
                      {row.map((cell, cellIndex) => (
                        <td
                          key={cellIndex}
                          className="border border-border px-4 py-2 text-sm text-muted-foreground"
                        >
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <ul className="space-y-1 ml-4">
              {slide.bullets?.map((point, index) => (
                <li key={index} className="text-sm text-muted-foreground relative">
                  <span className="absolute -left-4">•</span>
                  {point}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
};

export default SlideEditor;
