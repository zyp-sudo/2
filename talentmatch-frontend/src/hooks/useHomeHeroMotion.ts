import { useEffect, type RefObject } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export function useHomeHeroMotion(
  heroRef:RefObject<HTMLElement|null>,
  isLoggedIn:boolean,
){
  useEffect(()=>{
    const hero=heroRef.current;
    const page=hero?.closest<HTMLElement>(".home-editorial-page");
    if(!hero||!page)return;

    const reduceMotion=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const context=gsap.context(()=>{
      const titleLines=hero.querySelectorAll<HTMLElement>("[data-hero-line]");
      const heroPhoto=hero.querySelector<HTMLElement>("[data-hero-photo]");
      const heroImage=hero.querySelector<HTMLImageElement>("[data-hero-photo] img");
      const reveals=page.querySelectorAll<HTMLElement>("[data-home-reveal]");
      const collage=page.querySelectorAll<HTMLElement>("[data-collage]");
      const watermark=page.querySelector<HTMLElement>(".home-editorial-metrics__watermark");

      if(reduceMotion){
        gsap.set([...titleLines,...reveals,...collage],{clearProps:"all"});
        return;
      }

      gsap.fromTo(titleLines,
        {opacity:0,y:72},
        {opacity:1,y:0,duration:1.05,stagger:.12,ease:"power4.out"},
      );
      if(heroPhoto){
        gsap.fromTo(heroPhoto,
          {opacity:0,clipPath:"inset(8% 18% 8% 18%)"},
          {opacity:1,clipPath:"inset(0% 0% 0% 0%)",duration:1.1,ease:"power4.out",delay:.12},
        );
      }
      if(heroImage){
        gsap.fromTo(heroImage,
          {scale:1.02},
          {
            scale:1.13,
            ease:"none",
            scrollTrigger:{
              trigger:hero,
              start:"top top+=72",
              end:"bottom top",
              scrub:1,
            },
          },
        );
      }

      reveals.forEach((element,index)=>{
        if(hero.contains(element)){
          gsap.fromTo(element,
            {opacity:0,y:22},
            {opacity:1,y:0,duration:.72,ease:"power3.out",delay:.28+index*.05},
          );
          return;
        }
        gsap.fromTo(element,
          {opacity:0,y:44},
          {
            opacity:1,
            y:0,
            duration:.85,
            ease:"power3.out",
            scrollTrigger:{
              trigger:element,
              start:"top 88%",
              toggleActions:"play none none reverse",
            },
          },
        );
      });

      collage.forEach((element,index)=>{
        const fromLeft=element.dataset.collage==="left";
        gsap.fromTo(element,
          {opacity:0,x:fromLeft?-110:110,y:26,rotate:fromLeft?-1.2:1.2},
          {
            opacity:1,
            x:0,
            y:0,
            rotate:0,
            duration:1,
            delay:index*.08,
            ease:"power3.out",
            scrollTrigger:{
              trigger:element,
              start:"top 92%",
              toggleActions:"play none none reverse",
            },
          },
        );
      });

      if(watermark){
        gsap.fromTo(watermark,
          {xPercent:-8},
          {
            xPercent:4,
            ease:"none",
            scrollTrigger:{
              trigger:watermark.parentElement,
              start:"top bottom",
              end:"bottom top",
              scrub:1.2,
            },
          },
        );
      }
    },page);

    const refresh=window.requestAnimationFrame(()=>ScrollTrigger.refresh());
    return ()=>{
      window.cancelAnimationFrame(refresh);
      context.revert();
    };
  },[heroRef,isLoggedIn]);
}
