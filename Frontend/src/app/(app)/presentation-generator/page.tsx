'use client';

import DashboardLayout from '@/Components/Layout/DashboardLayout';
import { Card } from '@/Components/UI/Card';
import { useState } from 'react';
import { Presentation } from 'lucide-react';
import { toast } from '@/Hooks/useToast';
import axios from 'axios';
import PresentationOutput from '@/Components/UI/PresentationOutput';
import PresentationForm from '@/Components/UI/PresentationForm';
import CustomizePage, { PPTCustomizationData } from '@/Components/UI/CustomizePage';
import { createPPT, presentationGenerator, regenerateSlide } from '@/lib/constants';
import ProcessingOverlay from '@/Components/UI/ProcessingOverlay';

export interface TableData {
  headers: string[];
  rows: string[][];
}

export interface slideData {
  slide: number;
  type: string;
  title: string;
  bullets: string[];
  table?: TableData;
}

const PresentationGenerator = () => {
  const [slides, setslides] = useState<slideData[]>([]);
  const [isGenerating, setisGenerating] = useState<boolean>(false);
  const [isCreatingPPT, setisCreatingPPT] = useState<boolean>(false);
  const [regeneratingSlideId, setRegeneratingSlideId] = useState<number>();
  const [showCustomizePage, setShowCustomizePage] = useState<boolean>(false);
  const [numOfSlides, setNumOfSlides] = useState(10);
  const [topic, setTopic] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [tone, setTone] = useState('comprehensive')
  const [promptPPT, setPromptPPT] = useState('');

  const getErrorMessage = (error: unknown, fallback: string) => {
    if (!axios.isAxiosError(error)) return fallback;
    const { status, data } = error.response || {};
    const detail = (data as { detail?: string | Array<{ msg?: string } | string> })?.detail;
    const parts = Array.isArray(detail)
      ? detail.map((d: string | { msg?: string }) => (typeof d === 'string' ? d : d?.msg))
      : [typeof detail === 'string' ? detail : undefined];
    const msg = (parts.find(Boolean) as string | undefined)?.trim();
    if (!msg) return fallback;
    return status === 422 && msg.toLowerCase().includes('at least 3 characters')
      ? 'Please enter a slightly longer topic to generate a meaningful presentation.'
      : msg;
  };

  const handleUpdateSlide = (updatedSlide: slideData) => {
    const updatedSlides = slides.map((slide) => {
      return slide.slide == updatedSlide.slide ? updatedSlide : slide;
    });
    setslides(updatedSlides);
    toast({
      title: 'Slide updated',
      description: `Content of Slide ${updatedSlide.slide} is updated`,
    });
  };

  const handleRegenerateSlide = async (
    slideId: number,
    title: string,
    content: string[],
    prompt: string,
    numBullets: number
  ) => {
    setRegeneratingSlideId(slideId);
    try {
      const slide = slides.find((s) => s.slide === slideId);
      if (!slide) return;
  
      const formData = new FormData();
      formData.append('slide_number', slideId.toString());
      formData.append('slide_title', title);
      

      const currentSlideData = {
        title: title,
        content: content, // Keep as array or join based on backend expectation
        bullets: content // or however your slide structure looks
      };
      formData.append('current_slide', JSON.stringify(currentSlideData));
      
      formData.append('user_prompt', prompt);  
      formData.append('num_bullets', String(numBullets));
      formData.append('topic', topic);
      formData.append('tone', tone);
      
      files.forEach((file) => formData.append('files', file));
      
      const response = await axios.post(regenerateSlide, formData, {
        withCredentials: true,
      });
      
      console.log(response.data);
      const updatedData = slides.map((slide) => {
        return slide.slide === slideId
          ? {
              ...slide,
              type: response.data.slide.type || slide.type,
              title: response.data.slide.title,
              bullets: response.data.slide.bullets || [],
              table: response.data.slide.table,
            }
          : slide;
      });
      setslides(updatedData);
    } 
    catch(error: unknown) {
      console.log(error);
      const errorMessage = getErrorMessage(
        error,
        'Failed to regenerate slide. Please try again.'
      );
      toast({
        title: 'Slide Regeneration Failed',
        description: errorMessage,
        variant: 'destructive',
      });
    }
    finally {
      setRegeneratingSlideId(undefined);
    }
  };

  const handleGenerate = async (data: {
    numOfSlides: number;
    tone: string;
    prompt: string;
    files: File[];
  }) => {
    setisGenerating(true);
    try {
      const formData = new FormData();
      formData.append('num_slides', data.numOfSlides.toString());
      formData.append('topic', data.prompt);
      formData.append('tone', data.tone);
      formData.append('user_prompt', promptPPT)
      data.files.forEach((file) => formData.append('files', file));
      const response = await axios.post(presentationGenerator, formData, { withCredentials: true });
      console.log(response.data);
      setslides(response.data.slides);
      toast({
        title: 'Rachna',
        description: `Successfully created ${data.numOfSlides} slides.`,
      });
    } 
    catch (error: unknown) {
      console.log(error);
      const errorMessage = getErrorMessage(
        error,
        'Failed to generate presentation. Please try again.'
      );
      toast({
        title: 'Generation Failed',
        description: errorMessage,
        variant: 'destructive',
      });
    } 
    finally {
      setisGenerating(false);
    }
  };

  const handleDeleteSlide = (slideId: number) => {
    const slidesAfterDeletion = slides.filter((slide) => slide.slide !== slideId);
    const reSequencedSlides = slidesAfterDeletion.map((slide, index) => ({
      ...slide,
      slide: index + 1,
    }));
    console.log(reSequencedSlides);
    setslides(reSequencedSlides);
    toast({
      title: 'Slide Deleted',
      description: `Slide ${slideId} has been deleted successfully.`,
    });
  };

  const handleCreatePPT = () => {
    setShowCustomizePage(true);
  };

  const handleCustomizePPT = async (
    customizationData: PPTCustomizationData
  ): Promise<string | null> => {
    setisCreatingPPT(true);
    try {
      const formData = new FormData();
      formData.append('slides', JSON.stringify(slides));
      formData.append('heading', customizationData.heading);
      formData.append('template', customizationData.selectedTemplate.toString());
      formData.append('logo1_position', customizationData.logo1Position);
      formData.append('logo2_position', customizationData.logo2Position);
      formData.append('watermark', customizationData.watermark);

      if (customizationData.logo1) {
        formData.append('logo_1', customizationData.logo1);
      }
      if (customizationData.logo2) {
        formData.append('logo_2', customizationData.logo2);
      }

      const response = await axios.post(createPPT, formData, {
        withCredentials: true,
        responseType: 'blob',
      });

      if (!response.data || response.data.size === 0) {
        throw new Error('Received empty or invalid file data');
      }

      const blob = new Blob([response.data], {
        type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
      });

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `Presentation.pptx`;
      a.style.display = 'none';
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);

      toast({
        title: 'PPT Created Successfully',
        description: 'Your presentation is being downloaded.',
      });

      return url;
    } catch (error) {
      console.error('Error creating PPT:', error);
      if (axios.isAxiosError(error)) {
        console.error('Axios error details:', {
          status: error.response?.status,
          statusText: error.response?.statusText,
          data: error.response?.data,
          headers: error.response?.headers,
        });
      }

      toast({
        title: 'PPT Creation Failed',
        description:
          error instanceof Error ? error.message : 'Failed to create PPT. Please try again.',
        variant: 'destructive',
      });
      return null;
    } finally {
      setisCreatingPPT(false);
    }
  };

  const handleBackToSlides = () => {
    setShowCustomizePage(false);
  };

  // const handleRegenerateAll = async (userprompt: string) => {
  //   setisGeneratingAll(true);
  //   const formData = new FormData();
  //   formData.append('user_prompt', userprompt);
  //   formData.append('topic', topic);
  //   formData.append('num_slides', numOfSlides.toString());
  //   formData.append('slide_contents', JSON.stringify(slides));
  //   formData.append('tone', tone);
  //   files.forEach((file) => formData.append('files', file));
  //   try {
  //     const response = await axios.post(regenerateAll, formData, {
  //       withCredentials: true,
  //     });
  //     console.log(response.data);
  //     setslides(response.data.slides);
  //     toast({
  //       title: 'Regenerating All Slides',
  //       description: 'All slides are being regenerated. This may take a while.',
  //     });
  //   } catch (error) {
  //     console.log(error);
  //   } finally {
  //     setisGeneratingAll(false);
  //   }
  // };


  if (showCustomizePage) {
    return (
      <CustomizePage
        slides={slides}
        onBack={handleBackToSlides}
        onCreatePPT={handleCustomizePPT}
        isCreatingPPT={isCreatingPPT}
        setshowCustomizePage={setShowCustomizePage}
        initialHeading={topic}
      />
    );
  }

  return (
    <DashboardLayout
      title="RACHNA"
      description="Create professional presentations with AI-generated content"
    >
      <ProcessingOverlay
        isVisible={isGenerating}
        title="Generating Presentation"
        description="Creating professional slides with AI-generated content. This may take a few moments..."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-1 lg:sticky lg: self-start">
          <PresentationForm
            numOfSlides={numOfSlides}
            setNumOfSlides={setNumOfSlides}
            prompt={topic}
            setPrompt={setTopic}
            files={files}
            promptPPT = {promptPPT}
            setPromptPPT={setPromptPPT}
            tone={tone}
            setTemplate={setTone}
            setFiles={setFiles}
            onGenerate={handleGenerate}
            isGenerating={isGenerating}
          />
        </div>

        <div className="lg:col-span-2 lg:max-h-[calc(100vh-8rem)] overflow-y-auto custom-scrollbar pr-3">
          {slides.length > 0 ? (
            <PresentationOutput
              slides={slides}
              onUpdateSlide={handleUpdateSlide}
              onRegenerateSlide={handleRegenerateSlide}
              onDeleteSlide={handleDeleteSlide}
              onCreatePPT={handleCreatePPT}
              regeneratingSlideId={regeneratingSlideId}
              isCreatingPPT={isCreatingPPT}
         
            />
          ) : (
            <Card className="h-full flex flex-col items-center justify-center p-8 text-center">
              <Presentation size={64} className="text-muted-foreground mb-6 animate-pulse" />
              <h3 className="text-xl font-medium mb-2 bg-clip-text text-transparent bg-gradient-to-r from-primary via-emerald-400 to-primary/70">
                Your Presentation Will Appear Here
              </h3>
              <p className="text-muted-foreground max-w-md mb-6 animate-pulse">
                Fill out the form and click Generate Presentation to create your AI-powered slides
              </p>
              <div className="flex flex-wrap gap-3 justify-center max-w-md">
                <div className="bg-secondary px-3 py-1 rounded-full text-sm transition-transform duration-300 hover:scale-105">
                  Professional looking
                </div>
                <div className="bg-secondary px-3 py-1 rounded-full text-sm transition-transform duration-300 hover:scale-105">Content rich</div>
                <div className="bg-secondary px-3 py-1 rounded-full text-sm transition-transform duration-300 hover:scale-105">Ready to present</div>
                <div className="bg-secondary px-3 py-1 rounded-full text-sm transition-transform duration-300 hover:scale-105">Fully editable</div>
              </div>
            </Card>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default PresentationGenerator;