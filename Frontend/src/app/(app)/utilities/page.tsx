'use client';

import React from 'react';
import { motion } from 'framer-motion';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import {
  FileText,
  FilePlus,
  FileArchive,
  Scissors,
  ArrowRight,
  FileImage,
  MessageSquareLock
} from 'lucide-react';

const UtilitiesPage = () => {
  const pdfTools = [
    {
      id: 1,
      name: 'Compress PDF',
      description: 'Reduce PDF file size while maintaining quality for easy sharing and storage.',
      icon: <Scissors className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/compress-pdf',
    },
    {
      id: 2,
      name: 'PDF to Word',
      description: 'Convert PDF files to word formats.',
      icon: <FileArchive className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/pdf-to-word',
    },
    {
      id: 3,
      name: 'Word to PDF',
      description: 'Convert Word documents to PDF format.',
      icon: <FileText className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/word-to-pdf',
    },
    {
      id: 4,
      name: 'Protect PDF',
      description: 'Encrypt PDF files to prevent unauthorized access.',
      icon: <MessageSquareLock className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/protect-pdf',
    },
    {
      id: 5,
      name: 'Merge PDF',
      description: 'Combine multiple PDF files into a single document seamlessly.',
      icon: <FilePlus className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/merge-pdf',
    },
    {
      id: 6,
      name: 'PPT to PDF',
      description: 'Convert PowerPoint presentations to PDF format with layout preservation.',
      icon: <FileText className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/ppt-to-pdf',
    },
    // {
    //   id: 7,
    //   name: 'Edit PDF',
    //   description: 'Add or remove pages from PDF files.',
    //   icon: <Pencil className="w-6 h-6" />,
    //   color:
    //     'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
    //   route: null,
    // },
    {
      id: 8,
      name: 'Image to PDF',
      description: 'Convert images to PDF format.',
      icon: <FileImage className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/jpeg-to-pdf',
    },
    {
      id: 9,
      name: 'Convert PDF to Image',
      description: 'Permanently remove sensitive information from PDF documents.',
      icon: <FileImage className="w-6 h-6" />,
      color:
        'bg-army-olive/20 dark:bg-army-olive/40 hover:bg-army-olive/30 dark:hover:bg-army-olive/50 border-army-olive/40',
      route: '/utilities/pdf-to-jpeg',
    },
  ];

  const handleToolClick = (tool: (typeof pdfTools)[0]) => {
    if (tool.route) {
      window.location.href = tool.route;
    } else {
      alert(`Launching ${tool.name}...`);
    }
  };

  return (
    <DashboardLayout
      title="UTILITIES"
      description="Powerful PDF tools for document management and processing."
    >
      <div className="space-y-4">
        <motion.div
          className="bg-gradient-to-r from-army-olive/10 to-army-forest/10 dark:from-army-olive/30 dark:to-army-forest/30 backdrop-blur-sm rounded-lg px-6 py-3 border border-army-olive/20 dark:border-army-olive/40 shadow-md"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center gap-3">
            <div className="bg-army-olive/20 dark:bg-army-olive/40 p-2 rounded-lg">
              <FileText className="w-5 h-5 text-army-olive" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-army-olive font-serif">PDF Utilities</h1>
              <p className="text-xs text-army-steel">
                Complete PDF toolkit for document processing
              </p>
            </div>
          </div>
        </motion.div>

        <div className="grid grid-cols-3 gap-4">
          {pdfTools.map((tool, index) => (
            <motion.div
              key={tool.id}
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: index * 0.05, duration: 0.3 }}
              onClick={() => handleToolClick(tool)}
              className={`${tool.color} border rounded-lg p-4 cursor-pointer transition-all duration-200 flex flex-col justify-between group hover:shadow-lg`}
            >
              <div className="flex flex-col gap-2">
                <div className="flex items-start justify-between">
                  <div className="flex-shrink-0">
                    {React.cloneElement(tool.icon, {
                      className: 'w-7 h-7 text-foreground dark:text-black',
                    })}
                  </div>
                  <motion.div
                    className="w-9 h-9 rounded-full bg-background/50 flex items-center justify-center group-hover:bg-background transition-colors"
                    whileHover={{ scale: 1.1 }}
                    whileTap={{ scale: 0.95 }}
                  >
                    <ArrowRight className="w-4 h-4 text-foreground dark:text-white group-hover:translate-x-0.5 transition-transform" />
                  </motion.div>
                </div>
                <div>
                  <h3 className="font-semibold text-base text-foreground dark:text-black mb-1">
                    {tool.name}
                  </h3>
                  <p className="text-sm text-muted-foreground dark:text-black/70 line-clamp-2">
                    {tool.description}
                  </p>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default UtilitiesPage;
