// 'use client';

// import * as React from 'react';
// import { Button } from '@/Components/UI/Button';
// import { Input } from '@/Components/UI/Input';
// import { Label } from '@/Components/UI/Label';
// import { useState } from 'react';
// import {
//   Card,
//   CardContent,
//   CardDescription,
//   CardFooter,
//   CardHeader,
//   CardTitle,
// } from '@/Components/UI/Card';
// import { Mail, Lock, Award } from 'lucide-react';
// import Link from 'next/link';
// import axios from 'axios';
// import { useRouter } from 'next/navigation';
// import ArmyBackground from '@/Components/UI/ArmyBackground';
// import { motion } from 'framer-motion';
// import { login } from '@/lib/constants';
// import { useUserStore } from '@/lib/stores/userStore';
// import Image from 'next/image';

// async function hashPassword(password:string) {
//     const encoder = new TextEncoder();
//     const data = encoder.encode(password);
//     const hashBuffer = await crypto.subtle.digest('SHA-256', data);
//     const hashArray = Array.from(new Uint8Array(hashBuffer));
//     const hashHex = hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
//     return hashHex;
// }

// export default function Login() {
//   const [email, setEmail] = useState('user@example.com');
//   const [password, setPassword] = useState('userp');
//   const [role, setRole] = useState<string>('user')

//   const router = useRouter();
//   const { setUser } = useUserStore();
//   const onSubmit = async (e: React.FormEvent) => {
//     e.preventDefault();
//     const result = await handleLogin(email, password);
//     if (result.success) {
//       router.push('/dashboard');
//     } else {
//       console.log(result.message);
//     }
//   };

//   async function handleLogin(email: string, password: string) {
//     const params = new URLSearchParams();
//     const passwordHash = await hashPassword(password);

//     params.append('username', email);
//     params.append('password', passwordHash);
//     params.append('role', role);
//     try {
//       const response = await axios.post(login, params.toString(), {
//         headers: {
//           'Content-Type': 'application/x-www-form-urlencoded',
//         },
//         withCredentials: true,
//       });

//       if (response.status === 200) {
//         // Save user information to store
//         const userData = response.data;
//         if (userData.role && userData.first_name) {
//           setUser(userData.role, userData.first_name);
//         }
//         try { sessionStorage.setItem('entrySource', 'login'); } catch {}
//         router.push('/dashboard');
//         return { success: true };
//       } else {
//         return { success: false, message: 'Unexpected response from server.' };
//       }
//     } catch (error: unknown) {
//       let message = 'Login failed. Please try again.';

//       if (axios.isAxiosError(error)) {
//         if (error.response?.data?.detail) {
//           message = error.response.data.detail;
//         }
//       } else if (error instanceof Error) {
//         message = error.message;
//       }

//       return { success: false, message };
//     }
//   }

//   return (
//     <ArmyBackground variant="pattern">
//       <div className="min-h-screen flex items-center justify-center px-4 py-8">
//         <motion.div
//           initial={{ opacity: 0, y: 50, scale: 0.9 }}
//           animate={{ opacity: 1, y: 0, scale: 1 }}
//           transition={{ duration: 0.6, ease: 'easeOut' }}
//         >
//           <Card className="w-full max-w-md bg-white/95 border border-army-olive/20 shadow-xl backdrop-blur-sm">
//             <CardHeader className="space-y-4 text-center relative overflow-hidden">
//               <motion.div
//                 className="flex justify-center mb-4"
//                 initial={{ scale: 0 }}
//                 animate={{ scale: 1 }}
//                 transition={{ delay: 0.3, type: 'spring', stiffness: 200 }}
//               >
//                 <Link href="/" className="flex items-center gap-3">
//                   {/* <motion.div
//                     className="army-badge rounded-lg p-3 flex items-center justify-center"
//                     animate={{
//                       rotate: [0, 5, -5, 0],
//                     }}
//                     transition={{
//                       duration: 4,
//                       repeat: Infinity,
//                       ease: 'easeInOut',
//                     }}
//                   >
//                     <Shield className="w-8 h-8 text-white" />
//                   </motion.div> */}
//                   <Image src="/Images/sudarshan-ai-logo-1.jpeg" alt="logo" width={64} height={64} />
//                   <div>
//                     <span className="text-2xl font-bold text-army-olive font-serif">
//                       EKAM AI
//                     </span>
//                     <div className="flex items-center gap-1 text-army-copper text-xs flex-row-reverse">
//                       {/* <Star size={8} /> */}
//                       <span> as a Service</span>
//                       {/* <Star size={8} /> */}
//                     </div>
//                   </div>
//                 </Link>
//               </motion.div>

//               <motion.div
//                 initial={{ opacity: 0, y: 20 }}
//                 animate={{ opacity: 1, y: 0 }}
//                 transition={{ delay: 0.4 }}
//               >
//                 <CardTitle className="text-2xl text-army-forest font-serif"> Login</CardTitle>
//                 <CardDescription className="text-gray-700 font-medium">
//                   Enter your credentials to access EKAM AI
//                 </CardDescription>
//               </motion.div>

//               {/* Army rank decorations */}
//               <div className="absolute -top-2 -right-2 flex gap-1 opacity-60">
//                 <Award className="w-4 h-4 text-army-copper" />
//                 <Award className="w-3 h-3 text-army-copper" />
//               </div>
//             </CardHeader>
//             <CardContent className="space-y-6 relative">
//               <motion.form
//                 onSubmit={onSubmit}
//                 initial={{ opacity: 0 }}
//                 animate={{ opacity: 1 }}
//                 transition={{ delay: 0.5 }}
//               >
//                 <div className="space-y-5">
//                   <motion.div
//                     className="space-y-2"
//                     initial={{ x: -20, opacity: 0 }}
//                     animate={{ x: 0, opacity: 1 }}
//                     transition={{ delay: 0.6 }}
//                   >
//                     <Label htmlFor="email" className="text-army-forest font-semibold">
//                       Email
//                     </Label>
//                     <div className="relative">
//                       <Mail
//                         className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600"
//                         size={18}
//                       />
//                       <Input
//                         id="email"
//                         placeholder="officer@army.gov.in"
//                         type="email"
//                         value={email}
//                         onChange={(e) => setEmail(e.target.value)}
//                         className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500"
//                         required
//                       />
//                     </div>
//                   </motion.div>

//                   <motion.div
//                     className="space-y-2"
//                     initial={{ x: -20, opacity: 0 }}
//                     animate={{ x: 0, opacity: 1 }}
//                     transition={{ delay: 0.7 }}
//                   >
//                     <div className="flex items-center justify-between">
//                       <Label htmlFor="password" className="text-army-forest font-semibold">
//                         Password
//                       </Label>
//                     </div>
//                     <div className="relative">
//                       <Lock
//                         className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600"
//                         size={18}
//                       />
//                       <Input
//                         id="password"
//                         type="password"
//                         placeholder="••••••••"
//                         value={password}
//                         onChange={(e) => setPassword(e.target.value)}
//                         className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500"
//                         required
//                       />
//                     </div>
//                   </motion.div>

//                   <motion.div
//                     className="space-y-2"
//                     initial={{ x: -20, opacity: 0 }}
//                     animate={{ x: 0, opacity: 1 }}
//                     transition={{ delay: 0.7 }}
//                   >
//                     <div className="flex items-center justify-between">
//                       <Label htmlFor="role" className="text-army-forest font-semibold">
//                          Role
//                       </Label>
//                     </div>
//                     <div className="relative">
//                       <Lock
//                         className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-600"
//                         size={18}
//                       />
//                       <Input
//                         id="role"
//                         type="text"
//                         placeholder="••••••••"
//                         value={role}
//                         onChange={(e) => setRole(e.target.value)}
//                         className="pl-10 border-gray-300 focus:border-army-olive bg-white/95 text-gray-800 placeholder:text-gray-500"
//                         required
//                       />
//                     </div>
//                   </motion.div>
                    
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
//                       Login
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
//                 <span className="text-gray-700">New recruit? </span>
//                 <Link
//                   href="/signup"
//                   className="text-army-copper hover:text-army-olive font-semibold transition-colors"
//                 >
//                   Sign up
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

export default function Login() {
  redirect('https://iam2.army.mil/IAM/User');
}