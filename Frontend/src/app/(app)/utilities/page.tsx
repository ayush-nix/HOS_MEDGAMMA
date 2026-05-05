'use client';

import React from 'react';
import { motion } from 'framer-motion';
import DashboardLayout from '@/Components/Layout/DashboardLayout';
import {
  FileText,
  FilePlus,
  FileArchive,
  ArrowRight,
  FileImage,
  Lock,
  Zap
} from 'lucide-react';

const UtilitiesPage = () => {
  const pdfTools = [
    {
      id: 1,
      name: 'Compress PDF',
      description: 'Reduce PDF file size while maintaining quality for easy sharing and storage.',
      icon: <Zap className="w-7 h-7" />,
      iconBg: 'bg-purple-100',
      iconColor: 'text-purple-600',
      colorClass: 'card-purple',
      route: '/utilities/compress-pdf',
    },
    {
      id: 2,
      name: 'PDF to Word',
      description: 'Convert PDF files to word formats.',
      icon: <FileArchive className="w-7 h-7" />,
      iconBg: 'bg-blue-100',
      iconColor: 'text-blue-600',
      colorClass: 'card-blue',
      route: '/utilities/pdf-to-word',
    },
    {
      id: 3,
      name: 'Word to PDF',
      description: 'Convert Word documents to PDF format.',
      icon: <FileText className="w-7 h-7" />,
      iconBg: 'bg-cyan-100',
      iconColor: 'text-cyan-600',
      colorClass: 'card-cyan',
      route: '/utilities/word-to-pdf',
    },
    {
      id: 4,
      name: 'Protect PDF',
      description: 'Encrypt PDF files to prevent unauthorized access.',
      icon: <Lock className="w-7 h-7" />,
      iconBg: 'bg-orange-100',
      iconColor: 'text-orange-600',
      colorClass: 'card-orange',
      route: '/utilities/protect-pdf',
    },
    {
      id: 5,
      name: 'Merge PDF',
      description: 'Combine multiple PDF files into a single document seamlessly.',
      icon: <FilePlus className="w-7 h-7" />,
      iconBg: 'bg-emerald-100',
      iconColor: 'text-emerald-600',
      colorClass: 'card-emerald',
      route: '/utilities/merge-pdf',
    },
    {
      id: 7,
      name: 'Organize PDF',
      description: 'Reorder, rotate, delete, and arrange PDF pages before exporting.',
      icon: <FileText className="w-7 h-7" />,
      iconBg: 'bg-sky-100',
      iconColor: 'text-sky-600',
      colorClass: 'card-sky',
      route: '/utilities/organize-pdf',
    },
    {
      id: 10,
      name: 'Watermark PDF',
      description: 'Add a custom text watermark to protect your PDF documents.',
      icon: <FileText className="w-7 h-7" />,
      iconBg: 'bg-indigo-100',
      iconColor: 'text-indigo-600',
      colorClass: 'card-indigo',
      route: '/utilities/watermark',
    },
    {
      id: 6,
      name: 'PPT to PDF',
      description: 'Convert PowerPoint presentations to PDF format with layout preservation.',
      icon: <FileText className="w-7 h-7" />,
      iconBg: 'bg-rose-100',
      iconColor: 'text-rose-600',
      colorClass: 'card-rose',
      route: '/utilities/ppt-to-pdf',
    },
    {
      id: 8,
      name: 'Image to PDF',
      description: 'Convert images to PDF format.',
      icon: <FileImage className="w-7 h-7" />,
      iconBg: 'bg-amber-100',
      iconColor: 'text-amber-600',
      colorClass: 'card-amber',
      route: '/utilities/jpeg-to-pdf',
    },
    {
      id: 9,
      name: 'Convert PDF to Image',
      description: 'Convert PDF documents to images.',
      icon: <FileImage className="w-7 h-7" />,
      iconBg: 'bg-teal-100',
      iconColor: 'text-teal-600',
      colorClass: 'card-teal',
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
      <style>{`
        .glass-card {
          background: rgba(255, 255, 255, 0.6);
          backdrop-filter: blur(10px);
          -webkit-backdrop-filter: blur(10px);
          border: 1px solid rgba(255, 255, 255, 0.4);
          transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        }
        .glass-card:hover {
          transform: translateY(-4px);
          box-shadow: 0 20px 25px -5px rgb(0 0 0 / 0.1), 0 8px 10px -6px rgb(0 0 0 / 0.1);
          background: rgba(255, 255, 255, 0.95);
          border-color: rgba(255, 255, 255, 0.8);
        }
        
        /* Purple hover */
        .glass-card.card-purple:hover {
          box-shadow: 0 20px 40px -10px rgb(168, 85, 247 / 0.2), 0 8px 15px -5px rgb(168, 85, 247 / 0.15);
        }
        
        /* Blue hover */
        .glass-card.card-blue:hover {
          box-shadow: 0 20px 40px -10px rgb(59, 130, 246 / 0.2), 0 8px 15px -5px rgb(59, 130, 246 / 0.15);
        }
        
        /* Cyan hover */
        .glass-card.card-cyan:hover {
          box-shadow: 0 20px 40px -10px rgb(34, 211, 238 / 0.2), 0 8px 15px -5px rgb(34, 211, 238 / 0.15);
        }
        
        /* Orange hover */
        .glass-card.card-orange:hover {
          box-shadow: 0 20px 40px -10px rgb(249, 115, 22 / 0.2), 0 8px 15px -5px rgb(249, 115, 22 / 0.15);
        }
        
        /* Emerald hover */
        .glass-card.card-emerald:hover {
          box-shadow: 0 20px 40px -10px rgb(16, 185, 129 / 0.2), 0 8px 15px -5px rgb(16, 185, 129 / 0.15);
        }

        /* Sky hover */
        .glass-card.card-sky:hover {
          box-shadow: 0 20px 40px -10px rgb(14, 165, 233 / 0.2), 0 8px 15px -5px rgb(14, 165, 233 / 0.15);
        }
        
        /* Rose hover */
        .glass-card.card-rose:hover {
          box-shadow: 0 20px 40px -10px rgb(244, 63, 94 / 0.2), 0 8px 15px -5px rgb(244, 63, 94 / 0.15);
        }
        
        /* Amber hover */
        .glass-card.card-amber:hover {
          box-shadow: 0 20px 40px -10px rgb(245, 158, 11 / 0.2), 0 8px 15px -5px rgb(245, 158, 11 / 0.15);
        }
        
        /* Teal hover */
        .glass-card.card-teal:hover {
          box-shadow: 0 20px 40px -10px rgb(20, 184, 166 / 0.2), 0 8px 15px -5px rgb(20, 184, 166 / 0.15);
        }
        
        /* Indigo hover for watermark */
        .glass-card.card-indigo:hover {
          box-shadow: 0 20px 40px -10px rgb(99, 102, 241 / 0.2), 0 8px 15px -5px rgb(99, 102, 241 / 0.15);
        }
      `}</style>
      
      <div className="space-y-6">
        {/* Header */}
        <motion.div
          className="mb-10 p-5 rounded-2xl bg-[#eff3e8] border border-[#e2e8d8] flex items-center space-x-4"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="bg-green-100 p-2.5 rounded-lg">
            <FileText className="h-6 w-6 text-green-700" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-[#4a5d23]">PDF Utilities</h1>
            <p className="text-xs text-[#7a8d53] font-medium">Complete PDF toolkit for document processing</p>
          </div>
        </motion.div>

        {/* Grid Container */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {pdfTools.map((tool, index) => (
            <motion.div
              key={tool.id}
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              whileHover={{ scale: 1.02, y: -8 }}
              whileTap={{ scale: 0.98 }}
              transition={{ delay: index * 0.05, duration: 0.3 }}
              onClick={() => handleToolClick(tool)}
              className={`glass-card ${tool.colorClass} rounded-2xl p-6 relative group cursor-pointer`}
            >
              <motion.div 
                className="flex justify-between items-start mb-6"
                whileHover={{ scale: 1.05 }}
                transition={{ type: 'spring', stiffness: 400, damping: 10 }}
              >
                <motion.div 
                  className={`${tool.iconBg} ${tool.iconColor} p-2.5 rounded-lg`}
                  whileHover={{ rotate: 5 }}
                  transition={{ type: 'spring', stiffness: 300 }}
                >
                  {tool.icon}
                </motion.div>
                <motion.div 
                  className="bg-white/50 p-1.5 rounded-full group-hover:bg-white transition-colors duration-300"
                  whileHover={{ scale: 1.15, rotate: 90 }}
                  transition={{ type: 'spring', stiffness: 400 }}
                >
                  <ArrowRight className="h-4 w-4 text-slate-400 group-hover:text-slate-600 transition-colors" />
                </motion.div>
              </motion.div>
              <h3 className="text-base font-bold mb-1 text-slate-800">
                {tool.name}
              </h3>
              <p className="text-xs text-slate-500 leading-relaxed">
                {tool.description}
              </p>
            </motion.div>
          ))}
        </div>
      </div>
    </DashboardLayout>
  );
};

export default UtilitiesPage;
