import { useState, useEffect, useRef, MutableRefObject } from "react";

export function useIsVisible<T extends Element>(
  options: IntersectionObserverInit = { threshold: 1.0 },
  triggerOnce: boolean = true
): [MutableRefObject<T | null>, boolean] {
  const [isVisible, setIsVisible] = useState(false);
  const elementRef = useRef<T | null>(null);
  // Use ref to avoid re-running effect when options object reference changes
  const optionsRef = useRef(options);

  useEffect(() => {
    // Update ref when options change
    optionsRef.current = options;
  }, [options]);

  useEffect(() => {
    const element = elementRef.current;
    if (!element) return;

    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setIsVisible(true);
        if (triggerOnce) {
          observer.disconnect();
        }
      } else {
        if (!triggerOnce) {
          setIsVisible(false);
        }
      }
    }, optionsRef.current);

    observer.observe(element);

    return () => {
      observer.disconnect();
    };
  }, [triggerOnce]);

  return [elementRef, isVisible];
}
