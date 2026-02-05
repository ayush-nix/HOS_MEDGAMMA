import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { AlertTriangle, X } from 'lucide-react';
import { Button } from './Button';

interface ConfirmDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  description: string;
  confirmText?: string;
  cancelText?: string;
  variant?: 'danger' | 'warning' | 'info';
}

const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  isOpen,
  onClose,
  onConfirm,
  title,
  description,
  confirmText = 'Delete',
  cancelText = 'Cancel',
  variant = 'danger',
}) => {
  const handleConfirm = () => {
    onConfirm();
    onClose();
  };

  const variantStyles = {
    danger: {
      iconColor: 'text-red-500',
      bgColor: 'bg-red-500/10',
      buttonClass: 'bg-red-600 hover:bg-red-700 text-white',
    },
    warning: {
      iconColor: 'text-yellow-500',
      bgColor: 'bg-yellow-500/10',
      buttonClass: 'bg-yellow-600 hover:bg-yellow-700 text-white',
    },
    info: {
      iconColor: 'text-blue-500',
      bgColor: 'bg-blue-500/10',
      buttonClass: 'bg-blue-600 hover:bg-blue-700 text-white',
    },
  };

  const styles = variantStyles[variant];

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="absolute inset-0 bg-black/50 backdrop-blur-sm"
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 20 }}
            transition={{ type: 'spring', duration: 0.3 }}
            className="relative z-10 w-full max-w-md"
          >
            <div className="bg-white dark:bg-army-forest rounded-lg shadow-2xl border border-gray-200 dark:border-army-olive/30 overflow-hidden">
              <div className="relative p-6">
                <button
                  onClick={onClose}
                  className="absolute right-4 top-4 rounded-full p-1 hover:bg-gray-100 dark:hover:bg-army-olive/20 transition-colors"
                >
                  <X className="h-4 w-4 text-gray-500 dark:text-gray-400" />
                </button>

                <div className="flex items-start gap-4">
                  <div
                    className={`flex-shrink-0 w-12 h-12 rounded-full ${styles.bgColor} flex items-center justify-center`}
                  >
                    <AlertTriangle className={`h-6 w-6 ${styles.iconColor}`} />
                  </div>

                  <div className="flex-1 pt-1">
                    <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-2">
                      {title}
                    </h3>
                    <p className="text-sm text-gray-600 dark:text-gray-300 leading-relaxed">
                      {description}
                    </p>
                  </div>
                </div>
              </div>

              <div className="bg-gray-50 dark:bg-army-forest/50 px-6 py-4 flex items-center justify-end gap-3 border-t border-gray-200 dark:border-army-olive/20">
                <Button
                  variant="outline"
                  onClick={onClose}
                  className="border-gray-300 dark:border-army-olive/30 hover:bg-gray-100 dark:hover:bg-army-olive/10"
                >
                  {cancelText}
                </Button>
                <Button onClick={handleConfirm} className={styles.buttonClass}>
                  {confirmText}
                </Button>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};

export default ConfirmDialog;