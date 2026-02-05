import { Button } from './Button';
import { Card } from './Card';
import { FileText } from 'lucide-react';
import { slideData } from '@/app/(app)/presentation-generator/page';
import SlideEditor from './SlideEditor';

interface PresentationOutputProps {
  slides: slideData[];
  onUpdateSlide: (slide: slideData) => void;
  onRegenerateSlide: (slideId: number, title: string, content: string[], prompt: string, numBullets: number) => void;
  onDeleteSlide: (slideId: number) => void;
  onCreatePPT: () => void;
  regeneratingSlideId?: number;
  isCreatingPPT?: boolean;

}

const PresentationOutput: React.FC<PresentationOutputProps> = ({
  slides,
  onUpdateSlide,
  onRegenerateSlide,
  onDeleteSlide,
  onCreatePPT,
  regeneratingSlideId,
  isCreatingPPT = false,

}) => {

  return (
    <div className="space-y-6">
      <Card className="p-4">
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-xl font-semibold">Generated Presentation</h3>
          {/* <div className="flex items-center gap-3"> */}
            {/* <Button
              onClick={() => {
                setModificationPrompt('');
              }}
              disabled={isRegeneratingAll || isCreatingPPT}
              variant="outline"
              className="flex items-center gap-2"
            >
              {isRegeneratingAll ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-foreground"></div>
                  Regenerating All...
                </>
              ) : (
                <>
                  <RefreshCw className="h-4 w-4" />
                  Regenerate All
                </>
              )}
            </Button> */}
            <Button
              onClick={onCreatePPT}
              disabled={isCreatingPPT}
              className='self-center'
            >
              {isCreatingPPT ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-background"></div>
                  Creating PPT...
                </>
              ) : (
                <>
                  Create PPT
                </>
              )}
            </Button>
          {/* </div> */}
        </div>

        {/* <div className="mb-4">
          <label className="block text-sm font-medium mb-2">Modification Prompt *</label>
          <div className="flex gap-2 items-end">
            <Textarea
              placeholder="Describe changes you want to make to the content (e.g., 'Make it more technical', 'Add more examples', 'Simplify the language'...)"
              value={modificationPrompt}
              onChange={(e) => setModificationPrompt(e.target.value)}
              className="mb-2 flex-1"
              rows={2}
            />
          </div>
          <p className="text-xs text-muted-foreground">
            This prompt will be used when regenerating all slides to modify the content according to
            your needs.
          </p>
        </div> */}

        {/* <div className="text-md text-foreground mb-4">
          Review and edit your slides below. You can modify content directly or regenerate
          individual slides.
        </div> */}
      </Card>

      <div className="grid gap-4">
        {slides.map((slide) => {
          return (
            <SlideEditor
              key={slide.slide}
              slide={slide}
              onUpdate={(updated) =>
                onUpdateSlide({
                  slide: updated.slide,
                  title: updated.title,
                  type: updated.type,
                  bullets: updated.bullets,
                  table: updated.table,
                })
              }
              onRegenerate={(slideId, titel, content, prompt, numBullets) =>
                onRegenerateSlide(slideId, titel, content, prompt, numBullets)
              }
              onDelete={(slideId) => onDeleteSlide(slideId)}
              isRegenerating={regeneratingSlideId === slide.slide}
            />
          );
        })}
      </div>

      {slides.length > 0 && (
        <Card className="p-6 bg-muted/50">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <FileText className="h-5 w-5 text-primary" />
              <div>
                <h4 className="font-medium">Ready to create your presentation?</h4>
                <p className="text-sm text-muted-foreground">
                  {slides.length} slides prepared and ready for download
                </p>
              </div>
            </div>
            <Button onClick={onCreatePPT} disabled={isCreatingPPT} size="lg">
              {isCreatingPPT ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-background mr-2"></div>
                  Creating PPT...
                </>
              ) : (
                <>
                  Create PPT
                </>
              )}
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
};

export default PresentationOutput;
