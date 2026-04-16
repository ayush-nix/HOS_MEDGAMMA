// 'use client';
// import * as React from 'react';
// import {
//   Card,
//   CardContent,
//   CardFooter,
//   CardHeader,
//   CardTitle,
// } from '@/Components/UI/Card';
// import Link from 'next/link';
// import { useState } from 'react';
// import { Label } from '@/Components/UI/Label';
// import { Button } from '@/Components/UI/Button';
// import { Input } from '@/Components/UI/Input';
// import { Lock, Mail, User, Shield, Star, Award } from 'lucide-react';
// // import { signupSchema } from '@/lib/auth';
// import axios from 'axios';
// import { URL } from '@/lib/constants';
// import ArmyBackground from '@/Components/UI/ArmyBackground';
// import { motion } from 'framer-motion';
// import { useToast } from '@/Hooks/useToast';
// import { useRouter } from 'next/navigation';

// export default function SignUp() {
//   const [email, setEmail] = useState('');
//   const [password, setPassword] = useState('');
//   const [firstName, setfirstName] = useState('');
//   const [lastName, setlastName] = useState('');
//   const [errors, setErrors] = useState<{ [key: string]: string }>({});
//   const [role, setRole] = useState('user');
//   const { toast } = useToast();

//   const router = useRouter();

//   async function hashPassword(password:string) {
//     const encoder = new TextEncoder();
//     const data = encoder.encode(password);
//     const hashBuffer = await crypto.subtle.digest('SHA-256', data);
//     const hashArray = Array.from(new Uint8Array(hashBuffer));
//     const hashHex = hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
//     return hashHex;
// }

//   const handleSignUp = async (e: React.FormEvent) => {
//     e.preventDefault();
//     // const result = signupSchema.safeParse({
//     //   firstName,
//     //   lastName,
//     //   email,
//     //   password,
//     // });
//     // if (!result.success) {
//     //   const fieldErrors: { [key: string]: string } = {};
//     //   result.error.errors.forEach((err) => {
//     //     fieldErrors[err.path[0]] = err.message;
//     //   });
//     //   setErrors(fieldErrors);
//     //   return;
//     // }
//     setErrors({});

//     try {
//       const response = await axios.post(URL + '/api/v1/auth/users', {
//         id: email,
//         first_name: firstName,
//         last_name: lastName,
//         // email,
//         password: await hashPassword(password),
//         role
//       });
//       console.log(response.data);
//       toast({
//         title: 'User created successfully',
//         description: 'You can now login to your account',
//       });
//       router.push('/login');
//     } catch (err) {
//       console.log(err);
//     }
//   };

//   return (
//     <ArmyBackground variant="pattern">
//       <div className="min-h-screen flex items-center justify-center px-4 py-8">
//         <motion.div
//           initial={{ opacity: 0, y: 50, scale: 0.9 }}
//           animate={{ opacity: 1, y: 0, scale: 1 }}
//           transition={{ duration: 0.6, ease: "easeOut" }}
//         >
//           <Card className="w-full max-w-md bg-white/95 border border-army-olive/20 shadow-xl backdrop-blur-sm">
//             <CardHeader className="space-y-4 text-center relative overflow-hidden">
              
//               <motion.div 
//                 className="flex justify-center mb-4"
//                 initial={{ scale: 0 }}
//                 animate={{ scale: 1 }}
//                 transition={{ delay: 0.3, type: "spring", stiffness: 200 }}
//               >
//                 <Link href="/" className="flex items-center gap-3">
//                   <motion.div
//                     className="army-badge rounded-lg p-3 flex items-center justify-center"
//                     animate={{ 
//                       rotate: [0, 5, -5, 0],
//                     }}
//                     transition={{ 
//                       duration: 4, 
//                       repeat: Infinity, 
//                       ease: "easeInOut" 
//                     }}
//                   >
//                     <Shield className="w-8 h-8 text-white" />
//                   </motion.div>
//                   <div>
//                     <span className="text-2xl font-bold text-army-olive font-serif">
//                       EKAM AI
//                     </span>
//                     <div className="flex items-center gap-1 text-army-copper text-xs">
//                       <Star size={8} />
//                       <span> as a Service</span>
//                       <Star size={8} />
//                     </div>
//                   </div>
//                 </Link>
//               </motion.div>

//               <motion.div
//                 initial={{ opacity: 0, y: 20 }}
//                 animate={{ opacity: 1, y: 0 }}
//                 transition={{ delay: 0.4 }}
//               >
//                 <CardTitle className="text-2xl text-army-forest font-serif">Register on EKAM AI</CardTitle>
//               </motion.div>

//               {/* Army rank decorations */}
//               <div className="absolute -top-2 -right-2 flex gap-1 opacity-60">
//                 <Award className="w-4 h-4 text-army-copper" />
//                 <Award className="w-3 h-3 text-army-copper" />
//               </div>
//             </CardHeader>
//             <CardContent className="space-y-6 relative">
//               <motion.form 
//                 onSubmit={handleSignUp}
//                 initial={{ opacity: 0 }}
//                 animate={{ opacity: 1 }}
//                 transition={{ delay: 0.5 }}
//               >
//                 <div className="space-y-4">
//                   <div className="grid grid-cols-2 gap-4">
//                     <motion.div 
//                       className="space-y-2"
//                       initial={{ x: -20, opacity: 0 }}
//                       animate={{ x: 0, opacity: 1 }}
//                       transition={{ delay: 0.6 }}
//                     >
//                       <Label htmlFor="firstName" className="text-army-forest font-semibold">First Name</Label>
//                       <div className="relative">
//                         <User className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600" size={16} />
//                         <Input
//                           id="firstName"
//                           placeholder="Officer"
//                           value={firstName}
//                           onChange={(e) => setfirstName(e.target.value)}
//                           className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500 text-sm"
//                           required
//                         />
//                         {errors.firstName && (
//                           <p className="text-red-600 text-xs mt-1">{errors.firstName}</p>
//                         )}
//                       </div>
//                     </motion.div>

//                     <motion.div 
//                       className="space-y-2"
//                       initial={{ x: 20, opacity: 0 }}
//                       animate={{ x: 0, opacity: 1 }}
//                       transition={{ delay: 0.65 }}
//                     >
//                       <Label htmlFor="lastName" className="text-army-forest font-semibold">Last Name</Label>
//                       <div className="relative">
//                         <User className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600" size={16} />
//                         <Input
//                           id="lastName"
//                           placeholder="Singh"
//                           value={lastName}
//                           onChange={(e) => setlastName(e.target.value)}
//                           className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500 text-sm"
//                           required
//                         />
//                         {errors.lastName && (
//                           <p className="text-red-600 text-xs mt-1">{errors.lastName}</p>
//                         )}
//                       </div>
//                     </motion.div>
//                   </div>

//                   <motion.div 
//                     className="space-y-2"
//                     initial={{ x: -20, opacity: 0 }}
//                     animate={{ x: 0, opacity: 1 }}
//                     transition={{ delay: 0.7 }}
//                   >
//                     <Label htmlFor="email" className="text-army-forest font-semibold">Email</Label>
//                     <div className="relative">
//                       <Mail className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600" size={18} />
//                       <Input
//                         id="email"
//                         placeholder="Enter your email"
//                         type="email"
//                         value={email}
//                         onChange={(e) => setEmail(e.target.value)}
//                         className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500"
//                         required
//                       />
//                       {errors.email && <p className="text-red-600 text-xs mt-1">{errors.email}</p>}
//                     </div>
//                   </motion.div>
                  
//                   <motion.div 
//                     className="space-y-2"
//                     initial={{ x: -20, opacity: 0 }}
//                     animate={{ x: 0, opacity: 1 }}
//                     transition={{ delay: 0.75 }}
//                   >
//                       <Label htmlFor="password" className="text-army-forest font-semibold">Password</Label>
//                       <div className="relative">
//                         <Lock className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600" size={18} />
//                         <Input
//                           id="password"
//                           type="password"
//                           placeholder="Enter your password"
//                           value={password}
//                           onChange={(e) => setPassword(e.target.value)}
//                           className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500"
//                           required
//                         />
//                         {errors.password && (
//                           <p className="text-red-600 text-xs mt-1">{errors.password}</p>
//                         )}
//                       </div>
//                     </motion.div>

//                     <motion.div 
//                       className="space-y-2"
//                       initial={{ x: -20, opacity: 0 }}
//                       animate={{ x: 0, opacity: 1 }}
//                       transition={{ delay: 0.75 }}
//                     >
//                       <Label htmlFor="role" className="text-army-forest font-semibold">Role</Label>
//                       <Input
//                           id="role"
//                           type="text"
//                           placeholder="user"
//                           value={role}
//                           onChange={(e) => setRole(e.target.value)}
//                           className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500"
//                           required
//                         />
//                     </motion.div>
                    
//                   <motion.div
//                     initial={{ y: 20, opacity: 0 }}
//                     animate={{ y: 0, opacity: 1 }}
//                     transition={{ delay: 0.8 }}
//                     whileHover={{ scale: 1.02 }}
//                     whileTap={{ scale: 0.98 }}
//                   >
//                     <Button 
//                       type="submit" 
//                       className="w-full army-gradient-primary text-white font-bold py-3 hover:shadow-lg transition-all duration-300"
//                     >
//                       Register
//                     </Button>
//                   </motion.div>
//                 </div>
//               </motion.form>
//             </CardContent>
            
//             <CardFooter className="flex flex-col space-y-4 relative">
//               <motion.div 
//                 className="text-center text-sm"
//                 initial={{ opacity: 0 }}
//                 animate={{ opacity: 1 }}
//                 transition={{ delay: 0.9 }}
//               >
//                 <span className="text-gray-700">Already registered? </span>
//                 <Link href="/login" className="text-army-copper hover:text-army-olive font-semibold transition-colors">
//                     Login
//                 </Link>
//               </motion.div>
              
//               {/* Army motto */}
//               <motion.div 
//                 className="text-center text-xs text-gray-600 italic"
//                 initial={{ opacity: 0 }}
//                 animate={{ opacity: 1 }}
//                 transition={{ delay: 1 }}
//               >
//                 Service Before Self • जय हिंद
//               </motion.div>
//             </CardFooter>
//           </Card>
//         </motion.div>
//       </div>
//     </ArmyBackground>
//   );
// }

import { redirect } from 'next/navigation';

export default function SignUp() {
  redirect('https://iam2.army.mil/IAM/User');
}
