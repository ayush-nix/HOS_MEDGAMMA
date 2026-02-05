// import React from 'react';
// import { Category } from '@/app/(app)/sop-compendium/page';
// import { categories } from '@/lib/data';
// import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/Components/UI/Card';
// import { Check } from 'lucide-react';

// interface CategorySelectorProps {
//   selectedCategory: Category | null;
//   onCategorySelect: (category: Category) => void;
//   disabled?: boolean;
// }

// const CategorySelector: React.FC<CategorySelectorProps> = ({
//   selectedCategory,
//   onCategorySelect,
//   disabled = false,
// }) => {

//   return (
//     <div>
//       {categories.map((category) => {
//         return (
//           <Card
//             key={category.id}
//             className={`mt-1 transition-all overflow-y-auto duration-200 ${
//               disabled 
//                 ? 'opacity-50 cursor-not-allowed' 
//                 : 'cursor-pointer hover:shadow-md'
//             } ${
//               selectedCategory?.id === category.id
//                 ? 'ring-2 ring-brand-purple bg-brand-purple/5'
//                 : disabled ? '' : 'hover:bg-muted/50'
//             }`}
//             onClick={() => !disabled && onCategorySelect(category)}
//           >
//             <CardHeader className="pb-2">
//               <div className="flex items-start justify-between">
//                 <div className="flex items-center gap-2">
//                   <span className="text-lg">{category.icon}</span>
//                   <CardTitle className="text-sm font-medium">{category.name}</CardTitle>
//                 </div>
//                 {selectedCategory?.id === category.id && (
//                   <Check className="h-4 w-4 text-brand-purple" />
//                 )}
//               </div>
//             </CardHeader>
//             <CardContent className="pt-0">
//               <CardDescription className="text-xs mb-2">{category.description}</CardDescription>
//             </CardContent>
//           </Card>
//         );
//       })}
//     </div>
//   );
// };

// export default CategorySelector;
