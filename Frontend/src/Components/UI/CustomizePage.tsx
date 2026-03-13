'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { Card } from '@/Components/UI/Card';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import { Label } from '@/Components/UI/Label';
import { useState, useRef } from 'react';
import { ChevronLeft, Upload, X, Eye, EyeOff } from 'lucide-react';
import { slideData } from '../../app/(app)/presentation-generator/page';
import { toast } from '@/Hooks/useToast';
import Image from 'next/image';
import { templates } from '@/lib/data';

interface CustomizePPTProps {
  slides: slideData[];
  onBack: () => void;
  onCreatePPT: (customizationData: PPTCustomizationData) => Promise<string | null>;
  isCreatingPPT?: boolean;
  setshowCustomizePage?: (show: boolean) => void;
  initialHeading?: string;
}

export interface PPTCustomizationData {
  heading: string;
  selectedTemplate: string;
  logo1?: File;
  logo1Position: string;
  logo2?: File;
  logo2Position: string;
  watermark: string;
}

const positionOptions = [
  { value: 'top_left', label: 'Top Left' },
  { value: 'top_left+center', label: 'Top Left and Center' },
  { value: 'center', label: 'Center' },
  { value: 'none', label: 'None' },
];

const CustomizePage: React.FC<CustomizePPTProps> = ({
  slides,
  onBack,
  onCreatePPT,
  isCreatingPPT = false,
  setshowCustomizePage,
  initialHeading,
}) => {
  const [currentTemplateIndex, setCurrentTemplateIndex] = useState(0);
  const [heading, setHeading] = useState(initialHeading || '');
  const [logo1, setLogo1] = useState<File | null>(null);
  const [logo1Position, setLogo1Position] = useState('top_left');
  const [logo2, setLogo2] = useState<File | null>(null);
  const [logo2Position, setLogo2Position] = useState('top_right');
  const [watermark, setWatermark] = useState('');
  const [showPPTPreview, setShowPPTPreview] = useState(false);
  const [currentSlideIndex, setCurrentSlideIndex] = useState(0);
  const [pptCreated, setPptCreated] = useState(false);
  const thumbnailRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const thumbnailsContainerRef = useRef<HTMLDivElement>(null);

  const scrollToTemplate = (index: number) => {
    const thumbnail = thumbnailRefs.current[index];
    const container = thumbnailsContainerRef.current;

    if (thumbnail && container) {
      const containerRect = container.getBoundingClientRect();
      const thumbnailRect = thumbnail.getBoundingClientRect();

      if (thumbnailRect.left < containerRect.left || thumbnailRect.right > containerRect.right) {
        thumbnail.scrollIntoView({
          behavior: 'smooth',
          block: 'nearest',
          inline: 'center',
        });
      }
    }
  };

  // const nextTemplate = () => {
  //   const nextIndex = (currentTemplateIndex + 1) % templates.length;
  //   setCurrentTemplateIndex(nextIndex);
  //   scrollToTemplate(nextIndex);
  // };

  // const prevTemplate = () => {
  //   const prevIndex = currentTemplateIndex === 0 ? templates.length - 1 : currentTemplateIndex - 1;
  //   setCurrentTemplateIndex(prevIndex);
  //   scrollToTemplate(prevIndex);
  // };

  const handleLogoUpload = (file: File, logoNumber: 1 | 2) => {
    if (file.size > 5 * 1024 * 1024) {
      toast({
        title: 'File too large',
        description: 'Logo file must be less than 5MB',
        variant: 'destructive',
      });
      return;
    }

    if (!file.type.startsWith('image/')) {
      toast({
        title: 'Invalid file type',
        description: 'Please upload an image file',
        variant: 'destructive',
      });
      return;
    }

    if (logoNumber === 1) {
      setLogo1(file);
    } else {
      setLogo2(file);
    }
  };

  const removeLogo = (logoNumber: 1 | 2) => {
    if (logoNumber === 1) {
      setLogo1(null);
    } else {
      setLogo2(null);
    }
  };

  const handleCreatePPT = async () => {
    if (!heading.trim()) {
      toast({
        title: 'Heading required',
        description: 'Please enter a presentation heading',
        variant: 'destructive',
      });
      return;
    }

    const customizationData: PPTCustomizationData = {
      heading: heading.trim(),
      selectedTemplate: templates[currentTemplateIndex].name,
      logo1: logo1 || undefined,
      logo1Position,
      logo2: logo2 || undefined,
      logo2Position,
      watermark: watermark.trim(),
    };

    const result = await onCreatePPT(customizationData);
    if (result) {
      setPptCreated(true);
      toast({
        title: 'PPT Created Successfully',
        description: 'Your presentation has been created and is ready for download.',
      });
    }
  };

  const handleNewPresentation = () => {
    // Reset all form states
    setHeading('');
    setLogo1(null);
    setLogo1Position('none');
    setLogo2(null);
    setLogo2Position('none');
    setWatermark('');
    setCurrentTemplateIndex(0);
    setPptCreated(false);
    setShowPPTPreview(false);
    setCurrentSlideIndex(0);

    // Navigate back to main page
    if (setshowCustomizePage) {
      setshowCustomizePage(false);
    } else {
      onBack();
    }
  };

  return (
    <DashboardLayout
      title="Customize Presentation"
      description="Personalize your presentation with templates, logos, and branding"
    >
      <div className="space-y-6">
        <div className="flex items-center gap-4">
          <Button variant="outline" onClick={onBack} className="flex items-center gap-2">
            <ChevronLeft className="h-4 w-4" />
            Back to Slides
          </Button>
          <div>
            <h1 className="text-2xl font-bold">
              {pptCreated ? 'Create New Presentation' : 'Customize Your Presentation'}
            </h1>
            <p className="text-muted-foreground">
              {pptCreated
                ? 'Start fresh with a new presentation'
                : `${slides.length} slides ready for customization`}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          <div className="space-y-6">
            <Card className="p-6">
              <h3 className="text-lg font-semibold mb-4">Presentation Heading</h3>
              <div className="space-y-2">
                <Label htmlFor="heading">Title *</Label>
                <Input
                  id="heading"
                  required={true}
                  placeholder="Enter your presentation title..."
                  value={heading}
                  minLength={6}
                  onChange={(e) => setHeading(e.target.value)}
                  disabled={pptCreated}
                />
              </div>
            </Card>

            <Card className="p-6">
              <h3 className="text-lg font-semibold mb-4">Choose Template</h3>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-popover-foreground">
                    {templates[currentTemplateIndex].name}
                  </span>
                  {/* <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={prevTemplate}
                      className="p-1"
                      disabled={pptCreated}
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={nextTemplate}
                      className="p-1"
                      disabled={pptCreated}
                    >
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                  </div> */}
                </div>

                <div className="relative aspect-video bg-muted rounded-lg overflow-hidden">
                  <Image
                    loading="lazy"
                    src={templates[currentTemplateIndex].image}
                    alt={templates[currentTemplateIndex].name}
                    fill
                    className="object-cover"
                  />
                </div>

                <div className="flex gap-3 overflow-x-auto custom-scrollbar pb-2" ref={thumbnailsContainerRef}>
                  {templates.map((template, index) => (
                    <button
                      key={template.id}
                      ref={(el) => {
                        thumbnailRefs.current[index] = el;
                      }}
                      onClick={() => {
                        setCurrentTemplateIndex(index);
                        scrollToTemplate(index);
                      }}
                      disabled={pptCreated}
                      className={`flex-shrink-0 w-24 h-18 rounded border-2 transition-colors ${
                        index === currentTemplateIndex
                          ? 'border-primary bg-primary/10'
                          : 'border-muted hover:border-muted-foreground'
                      } ${pptCreated ? 'opacity-50 cursor-not-allowed' : ''}`}
                    >
                      <Image
                        loading="lazy"
                        src={template.image}
                        alt={template.name}
                        width={96}
                        height={72}
                        className="w-full h-full object-cover"
                      />
                    </button>
                  ))}
                </div>
              </div>
            </Card>

            {/* Logo Uploads */}
            <Card className="p-4">
              <h3 className="text-lg font-semibold mb-3">Add Logos (Optional)</h3>
              <div className="space-y-3">
                <div className="space-y-2">
                  <Label className="text-sm">
                    Logo 1 (You can also put this logo in the center)
                  </Label>
                  <div className="flex gap-2 items-center">
                    <div className="flex-1">
                      {logo1 ? (
                        <div className="flex items-center gap-2 p-2 border rounded">
                          <div className="w-6 h-6 relative overflow-hidden rounded">
                            <Image
                              src={URL.createObjectURL(logo1)}
                              alt="Logo 1"
                              fill
                              className="object-cover"
                            />
                          </div>
                          <span className="text-sm flex-1 truncate">{logo1.name}</span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => removeLogo(1)}
                            className="p-1 h-6 w-6"
                            disabled={pptCreated}
                          >
                            <X className="h-3 w-3" />
                          </Button>
                        </div>
                      ) : (
                        <label
                          className={`flex items-center justify-center p-3 border-2 border-dashed border-muted-foreground/25 rounded-lg cursor-pointer hover:border-muted-foreground/50 transition-colors ${pptCreated ? 'opacity-50 cursor-not-allowed' : ''}`}
                        >
                          <div className="text-center">
                            <Upload className="h-4 w-4 mx-auto mb-1 text-muted-foreground" />
                            <span className="text-xs text-muted-foreground">Upload</span>
                          </div>
                          <input
                            type="file"
                            accept="image/*"
                            className="hidden"
                            disabled={pptCreated}
                            onChange={(e) =>
                              e.target.files?.[0] && handleLogoUpload(e.target.files[0], 1)
                            }
                          />
                        </label>
                      )}
                    </div>
                    <select
                      value={logo1Position}
                      onChange={(e) => setLogo1Position(e.target.value)}
                      className="px-2 py-1 border rounded text-xs w-24 bg-background"
                      disabled={pptCreated}
                    >
                      {positionOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Logo 2 */}
                <div className="space-y-2">
                  <Label className="text-sm">Logo 2 (You can set the position of the logo)</Label>
                  <div className="flex gap-2 items-center">
                    <div className="flex-1">
                      {logo2 ? (
                        <div className="flex items-center gap-2 p-2 border rounded">
                          <div className="w-6 h-6 relative overflow-hidden rounded">
                            <Image
                              src={URL.createObjectURL(logo2)}
                              alt="Logo 2"
                              fill
                              className="object-cover"
                            />
                          </div>
                          <span className="text-sm flex-1 truncate">{logo2.name}</span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => removeLogo(2)}
                            className="p-1 h-6 w-6"
                            disabled={pptCreated}
                          >
                            <X className="h-3 w-3" />
                          </Button>
                        </div>
                      ) : (
                        <label
                          className={`flex items-center justify-center p-3 border-2 border-dashed border-muted-foreground/25 rounded-lg cursor-pointer hover:border-muted-foreground/50 transition-colors ${pptCreated ? 'opacity-50 cursor-not-allowed' : ''}`}
                        >
                          <div className="text-center">
                            <Upload className="h-4 w-4 mx-auto mb-1 text-muted-foreground" />
                            <span className="text-xs text-muted-foreground">Upload</span>
                          </div>
                          <input
                            type="file"
                            accept="image/*"
                            className="hidden"
                            disabled={pptCreated}
                            onChange={(e) =>
                              e.target.files?.[0] && handleLogoUpload(e.target.files[0], 2)
                            }
                          />
                        </label>
                      )}
                    </div>
                    <select
                      value={logo2Position}
                      onChange={(e) => setLogo2Position(e.target.value)}
                      className="px-2 py-1 border rounded text-xs w-24 bg-background"
                      disabled={pptCreated}
                    >
                      <option value="top_right">Top Right</option>
                      <option value="none">None</option>
                    </select>
                  </div>
                </div>
              </div>
            </Card>

            <Card className="p-6">
              <h3 className="text-lg font-semibold mb-4">Watermark</h3>
              <div className="space-y-2">
                <Label htmlFor="watermark">Watermark Text</Label>
                <Input
                  id="watermark"
                  placeholder="Enter watermark text (optional)..."
                  value={watermark}
                  onChange={(e) => setWatermark(e.target.value)}
                  disabled={pptCreated}
                />
                <p className="text-xs text-muted-foreground">
                  This text will appear as a subtle watermark on all slides
                </p>
              </div>
            </Card>

            {pptCreated && (
              <Card className="p-4 border-green-200 bg-green-50">
                <div className="flex items-center gap-3">
                  <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                  <div>
                    <h4 className="font-medium text-green-800">
                      Presentation Created Successfully!
                    </h4>
                    <p className="text-sm text-green-600">
                      Your PPT has been downloaded. In case you want to create a new presentation,
                      click on the button below.
                    </p>
                  </div>
                </div>
              </Card>
            )}

            <Button
              onClick={pptCreated ? handleNewPresentation : handleCreatePPT}
              disabled={isCreatingPPT || (!heading.trim() && !pptCreated)}
              variant={pptCreated ? 'outline' : 'default'}
              className="w-full"
              size="lg"
            >
              {isCreatingPPT ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-background mr-2"></div>
                  Creating Presentation...
                </>
              ) : pptCreated ? (
                'New Presentation'
              ) : (
                'Create Presentation'
              )}
            </Button>
          </div>

          <div className="space-y-6">
            <Card className="p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-semibold">Preview</h3>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setShowPPTPreview(!showPPTPreview)}
                    className="flex items-center gap-2"
                  >
                    {showPPTPreview ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    {showPPTPreview ? 'Hide Slides' : 'Show Slides Content'}
                  </Button>
                </div>
              </div>

              {showPPTPreview ? (
                <div className="space-y-4">
                  {/* Slide Navigation */}
                  <div className="flex items-center justify-between">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentSlideIndex(Math.max(0, currentSlideIndex - 1))}
                      disabled={currentSlideIndex === 0}
                    >
                      Previous
                    </Button>
                    <span className="text-sm text-muted-foreground">
                      Slide {currentSlideIndex + 1} of {slides.length}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        setCurrentSlideIndex(Math.min(slides.length - 1, currentSlideIndex + 1))
                      }
                      disabled={currentSlideIndex === slides.length - 1}
                    >
                      Next
                    </Button>
                  </div>

                  <div className="aspect-video bg-muted rounded-lg p-6">
                    <div className="h-full flex flex-col">
                      <div className="flex-1 min-h-fit">
                        <h3 className="text-lg font-semibold mb-4 text-center">
                          {slides[currentSlideIndex]?.title || 'Slide Title'}
                        </h3>
                        <ul className="space-y-2">
                          {slides[currentSlideIndex]?.bullets.map((point, index) => (
                            <li key={index} className="flex items-start gap-2">
                              <span className="w-2 h-2 bg-primary rounded-full mt-2 flex-shrink-0"></span>
                              <span className="text-sm">{point}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="aspect-video bg-muted rounded-lg p-4">
                    <div className="h-full flex flex-col">
                      <div className="text-center flex-1 flex items-center justify-center">
                        <h2 className="text-xl font-bold">
                          {pptCreated
                            ? 'Ready for New Presentation'
                            : heading || 'Your Presentation Title'}
                        </h2>
                      </div>
                    </div>
                  </div>

                  <div className="text-sm text-muted-foreground">
                    {pptCreated ? (
                      <>
                        <p>• Click &quot;New Presentation&quot; to start fresh</p>
                        <p>• All fields will be reset</p>
                        <p>• You can customize everything again</p>
                      </>
                    ) : (
                      <>
                        <p>• Template: {templates[currentTemplateIndex].name}</p>
                        <p>
                          • Logos: {logo1 ? 'Logo 1' : 'None'} {logo2 ? '+ Logo 2' : ''}
                        </p>
                        <p>• Watermark: {watermark || 'None'}</p>
                        <p>• Total Slides: {slides.length}</p>
                      </>
                    )}
                  </div>
                </div>
              )}
            </Card>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

export default CustomizePage;
