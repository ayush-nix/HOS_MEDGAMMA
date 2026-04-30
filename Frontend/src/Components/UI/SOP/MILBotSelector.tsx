import React, { useState, useMemo } from 'react';
import { Category, SelectedBot } from '@/app/(app)/sop-compendium/page';
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/Components/UI/Card';
import { Badge } from '@/Components/UI/Badge';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/Components/UI/accordion';
import { Shield, Check, FileText, X, CheckSquare, Square, Search, XCircle } from 'lucide-react';
import { Button } from '@/Components/UI/Button';
import { Input } from '@/Components/UI/Input';
import type { MultiBotSelection } from '@/lib/stores/sopStore';

interface MILBotSelectorProps {
  categories: Category[];
  selectedBot: SelectedBot | null;
  onBotSelect: (bot: SelectedBot) => void;
  disabled?: boolean;
  loading?: boolean;
  // Multi-bot mode props
  isMultiBotMode?: boolean;
  selectedBots?: MultiBotSelection[];
  onMultiBotToggle?: (bot: MultiBotSelection) => void;
  onClearAll?: () => void;
  isSessionLocked?: boolean; // When true, bot selection is locked for the session
}

interface FilesModalProps {
  isOpen: boolean;
  onClose: () => void;
  botName: string;
  files: { filename: string }[];
}

const FilesModal: React.FC<FilesModalProps> = ({ isOpen, onClose, botName, files }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center ">
      {/* Backdrop */}
      <div 
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />
      
      {/* Modal */}
      <div className="relative bg-background border-2 border-army-olive/30 rounded-lg shadow-xl max-w-md w-full mx-4 max-h-[80vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-army-olive/20">
          <div className="flex items-center gap-2">
            <FileText className="h-5 w-5 text-army-olive" />
            <h3 className="font-semibold text-lg">Files in {botName}</h3>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={onClose}
            className="h-8 w-8 p-0 hover:bg-army-olive/10"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-4">
          {files.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <FileText className="h-12 w-12 mx-auto mb-2 opacity-50" />
              <p>No files available</p>
            </div>
          ) : (
            <div className="space-y-2">
              {files.map((file, index) => (
                <div
                  key={index}
                  className="flex items-center gap-3 p-3 rounded-lg border border-army-olive/20 bg-muted/30 hover:bg-muted/50 transition-colors"
                >
                  <FileText className="h-4 w-4 text-army-olive flex-shrink-0" />
                  <span className="text-sm break-all">{file.filename}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-army-olive/20">
          <div className="text-sm text-muted-foreground">
            Total files: <span className="font-semibold text-foreground">{files.length}</span>
          </div>
        </div>
      </div>
    </div>
  );
};

const MILBotSelector: React.FC<MILBotSelectorProps> = ({
  categories,
  selectedBot,
  onBotSelect,
  disabled = false,
  loading = false,
  isMultiBotMode = false,
  selectedBots = [],
  onMultiBotToggle,
  onClearAll,
  isSessionLocked = false,
}) => {
  // In multi-bot mode, selection is disabled if session is locked
  const isSelectionDisabled = disabled || (isMultiBotMode && isSessionLocked);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedBotFiles, setSelectedBotFiles] = useState<{ botName: string; files: { filename: string }[] }>({
    botName: '',
    files: [],
  });
  const [searchQuery, setSearchQuery] = useState('');

  const handleFilesClick = (e: React.MouseEvent, botName: string, files: { filename: string }[]) => {
    e.stopPropagation(); // Prevent bot selection when clicking files
    setSelectedBotFiles({ botName, files });
    setIsModalOpen(true);
  };

  // Filter categories and bots based on search
  const filteredCategories = useMemo(() => {
    if (!searchQuery.trim()) return categories;
    const q = searchQuery.toLowerCase();
    return categories
      .map((cat) => ({
        ...cat,
        domains: cat.domains.filter(
          (bot) =>
            bot.name.toLowerCase().includes(q) ||
            bot.description.toLowerCase().includes(q) ||
            (bot.files || []).some((file) =>
              file.filename.toLowerCase().includes(q)
            )
        ),
      }))
      .filter((cat) => cat.domains.length > 0);
  }, [categories, searchQuery]);

  if (loading) {
    return (
      <div className="space-y-3">
        {[...Array(3)].map((_, i) => (
          <Card key={i} className="animate-pulse">
            <CardContent className="p-4">
              <div className="h-4 bg-muted rounded w-3/4 mb-2" />
              <div className="h-3 bg-muted rounded w-1/2" />
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  if (!categories || categories.length === 0) {
    return (
      <Card>
        <CardContent className="py-8 text-center">
          <Shield className="h-12 w-12 mx-auto mb-4 opacity-50 text-muted-foreground" />
          <p className="text-muted-foreground">No MIL bots available</p>
        </CardContent>
      </Card>
    );
  }

  // Single selection check
  const isSelected = (categoryName: string, botName: string) => {
    return selectedBot?.categoryName === categoryName && selectedBot?.botName === botName;
  };

  // Multi-selection check
  const isMultiSelected = (botName: string) => {
    return selectedBots.some(b => b.botName === botName);
  };

  const handleBotClick = (category: Category, bot: { name: string; description: string }) => {
    if (isSelectionDisabled) return;

    const botSelection: MultiBotSelection = {
      categoryName: category.category,
      botName: bot.name,
      description: bot.description,
    };

    if (isMultiBotMode && onMultiBotToggle) {
      // In multi-bot mode, toggle selection
      onMultiBotToggle(botSelection);
    } else {
      // In single mode, use normal selection
      onBotSelect({
        categoryName: category.category,
        botName: bot.name,
        description: bot.description,
      });
    }
  };

  return (
    <>
      <FilesModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        botName={selectedBotFiles.botName}
        files={selectedBotFiles.files}
      />
      <div className="space-y-3 mt-2">
        {/* Search and Clear All */}
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="absolute left-2.5 top-1/2  -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search by bot name or filename..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-8 h-9"
              disabled={disabled}
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
          {isMultiBotMode && selectedBots.length > 0 && onClearAll && !isSessionLocked && (
            <Button
              variant="outline"
              size="sm"
              onClick={onClearAll}
              className="h-9 text-destructive border-destructive/50 hover:bg-destructive/10"
            >
              <XCircle className="h-4 w-4 mr-1" />
              Clear
            </Button>
          )}
        </div>

        {filteredCategories.length === 0 && searchQuery && (
          <div className="text-center py-6 text-muted-foreground text-sm">
            No bots or filenames found for &quot;{searchQuery}&quot;
          </div>
        )}

        <Accordion type="single" collapsible className="space-y-3">
          {filteredCategories.map((category, categoryIndex) => (
          <AccordionItem key={categoryIndex} value={categoryIndex.toString()}>
            <Card className="border-2 border-army-olive/30 hover:border-army-olive/50 transition-colors shadow-sm">
              <AccordionTrigger className="hover:no-underline group">
                <CardHeader className="w-full py-4">
                  <div className="flex items-center justify-between w-full">
                    <div className="text-left min-w-0 flex-1">
                      <CardTitle className="text-base font-semibold truncate group-hover:text-army-olive transition-colors">
                        {category.category}
                      </CardTitle>
                      <CardDescription className="text-sm mt-1">
                        {category.domains.length} MIL Bot{category.domains.length !== 1 ? 's' : ''}{' '}
                        available
                      </CardDescription>
                    </div>
                    <Badge variant="secondary" className="ml-2 bg-army-olive/10 text-army-olive border border-army-olive/30 font-semibold">
                      {category.domains.length}
                    </Badge>
                  </div>
                </CardHeader>
              </AccordionTrigger>

              <AccordionContent>
                <CardContent className="pt-0 pb-4 px-3">
                  <div className="space-y-2.5">
                    {category.domains.map((bot, botIndex) => {
                      const isSingleSelected = isSelected(category.category, bot.name);
                      const isMultiSelectedBot = isMultiSelected(bot.name);
                      const isCurrentlySelected = isMultiBotMode ? isMultiSelectedBot : isSingleSelected;

                      return (
                        <Card
                          key={botIndex}
                          className={`transition-all duration-200 border-2 ${
                            isSelectionDisabled
                              ? 'opacity-50 cursor-not-allowed border-muted-foreground/20'
                              : 'cursor-pointer hover:shadow-md border-army-olive/20'
                          } ${
                            isCurrentlySelected
                              ? 'ring-1 ring-army-olive/40 bg-army-olive/5 border-army-olive/30 shadow-md'
                              : isSelectionDisabled
                                ? ''
                                : 'hover:bg-army-olive/5 hover:border-army-olive/40'
                          }`}
                          onClick={() => handleBotClick(category, bot)}
                        >
                          <CardContent className="p-4">
                            <div className="flex items-start justify-between gap-3">
                              <div className="flex items-start gap-3 flex-1 min-w-0">
                                {/* Show checkbox in multi-bot mode, shield icon in single mode */}
                                {isMultiBotMode ? (
                                  <div className={`flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center ${
                                    isMultiSelectedBot
                                      ? 'bg-army-olive text-white'
                                      : 'bg-army-olive/10 text-army-olive'
                                  }`}>
                                    {isMultiSelectedBot ? (
                                      <CheckSquare className="h-4 w-4" />
                                    ) : (
                                      <Square className="h-4 w-4" />
                                    )}
                                  </div>
                                ) : (
                                  <div className={`flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center ${
                                    isSingleSelected
                                      ? 'bg-army-olive text-white'
                                      : 'bg-army-olive/10 text-army-olive'
                                  }`}>
                                    <Shield className="h-4 w-4" />
                                  </div>
                                )}
                                <div className="flex-1 min-w-0">
                                  <h4 className="text-sm font-semibold truncate mb-1">{bot.name}</h4>
                                  <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
                                    {bot.description}
                                  </p>
                                  <div className="flex items-center gap-2 mt-2 flex-wrap">
                                    {bot.files.length > 0 && (
                                      <div
                                        className="flex items-center gap-1.5 cursor-pointer hover:underline group/files"
                                        onClick={(e) => handleFilesClick(e, bot.name, bot.files)}
                                        title="Click to view files"
                                      >
                                        <FileText className="h-3 w-3 text-army-olive group-hover/files:scale-110 transition-transform" />
                                        <span className="text-xs text-army-olive font-medium">
                                          {bot.files.length} file{bot.files.length !== 1 ? 's' : ''}
                                        </span>
                                      </div>
                                    )}
                                    {bot.is_private && (
                                      <Badge variant="destructive" className="text-[10px] uppercase tracking-wide">
                                        Private
                                      </Badge>
                                    )}
                                  </div>
                                </div>
                              </div>
                              {/* Show check mark for selected items */}
                              {isCurrentlySelected && !isMultiBotMode && (
                                <div className="flex-shrink-0">
                                  <div className="w-5 h-5 rounded-full bg-army-olive flex items-center justify-center">
                                    <Check className="h-3 w-3 text-white" />
                                  </div>
                                </div>
                              )}
                            </div>
                          </CardContent>
                        </Card>
                      );
                    })}
                  </div>
                </CardContent>
              </AccordionContent>
            </Card>
          </AccordionItem>
        ))}
      </Accordion>
    </div>
    </>
  );
};

export default MILBotSelector;