// import Header from '@/Components/Pages/Header';
// import Hero from '@/Components/Pages/Hero';
// import ArmyBackground from '@/Components/UI/ArmyBackground';

// export default function Home() {
//   return (
//     <ArmyBackground variant="pattern">
//       <div>
//         <Header />
//         <Hero />
//       </div>
//     </ArmyBackground>
//   );
// }


import { redirect } from 'next/navigation';

export default function Home() {
  redirect('https://iam2.army.mil/IAM/User');
}