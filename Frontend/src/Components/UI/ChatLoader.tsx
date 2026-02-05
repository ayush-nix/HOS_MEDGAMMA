import React from 'react';

const ChatLoader: React.FC = () => (
  <div className="flex items-center space-x-2">
    <div className="flex items-center space-x-1">
      <span className="block w-2 h-2 rounded-full bg-army-olive animate-bounce [animation-delay:-0.32s]"></span>
      <span className="block w-2 h-2 rounded-full bg-army-olive animate-bounce [animation-delay:-0.16s]"></span>
      <span className="block w-2 h-2 rounded-full bg-army-olive animate-bounce"></span>
    </div>
    <span className="text-sm text-muted-foreground italic">AI is thinking...</span>
  </div>
);

export default ChatLoader;
