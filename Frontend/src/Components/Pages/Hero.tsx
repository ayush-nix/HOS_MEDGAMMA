'use client';
import { Button } from '../UI/Button';
import { useRouter } from 'next/navigation';
import Image from 'next/image';

const Hero = () => {
  const router = useRouter();

  const handleGetStarted = () => {
    const user = localStorage.getItem('user');
    if (user) {
      router.push('/dashboard');
    } else {
      router.push('https://iam2.army.mil/IAM/User');
    }
  };

  return (
    <section
      id="hero"
      // className="relative min-h-[80vh] flex items-center overflow-hidden bg-gradient-to-br from-purple-50 to-purple-100"
      className="relative min-h-[80vh] flex items-center overflow-hidden 
      h-[100dvh] bg-cover bg-center "
      style={{
        backgroundImage: `url(/Images/hero-bg.jpg)`,
      }}
    >
      <div className="container mx-auto px-4 py-16 z-20 relative ">
        <div className="max-w-4xl mx-auto text-center flex flex-col items-center">
          {/* <div className="mb-8 opacity-0 animate-fade-in">
            <p className="text-sm text-gray-600">
              Winner of <span className="text-army-olive font-semibold">▶ Accenture</span> & <span className="text-red-600 font-semibold">🛡 Harvard Award</span>
            </p>
          </div> */}

          <h1 className="text-4xl md:text-5xl lg:text-6xl font-bold text-gray-900 mb-6 opacity-0 animate-fade-in mt-20">
            Empowering Indian Army with{' '}
            <span className="bg-gradient-to-r from-army-olive via-army-gold to-army-copper bg-clip-text text-transparent">
              Intelligent AI Solutions
            </span>
          </h1>

          <div className="text-lg md:text-lg text-gray-700 mb-6 max-w-3xl mx-auto opacity-0 animate-fade-in-delay-1">
            Enhancing military operations through advanced AI technology.
            <p>AI-driven solutions for a secure tomorrow</p>
          </div>

          <Image
            src={'/Images/army-logo.png'}
            priority
            alt="army-logo"
            width={80}
            height={80}
            className="size-20 my-4 animate-fade-in-delay-1"
          />
          <p className="text-gray-500 text-2xl font-bold mb-6">
            स्वयं से पहले सेवा
            <span className="block text-lg text-gray-600 mt-2">Service Before Self</span>
          </p>

          <div className="flex flex-col sm:flex-row justify-center gap-4 opacity-0 animate-fade-in-delay-2 max-w-md mx-auto">
            {/* <input
              type="email"
              placeholder="Enter your work email"
              className="flex-1 px-4 py-3 rounded-lg border border-gray-300 focus:outline-none focus:ring-2 focus:ring-army-olive focus:border-transparent"
            /> */}

            <Button
              size="lg"
              onClick={handleGetStarted}
              className="bg-gradient-to-r from-purple-600 text-xl to-pink-500 hover:from-purple-700 hover:to-pink-600 text-white px-8 py-3 rounded-lg font-semibold"
            >
              Get Started →
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
};

export default Hero;
