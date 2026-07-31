import { useEffect, type RefObject } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export function useHomeHeroMotion(
  heroRef:RefObject<HTMLElement|null>,
  isLoggedIn:boolean,
  splashReady=true,
){
  useEffect(()=>{
    if(!splashReady)return;
    const hero=heroRef.current;
    const page=hero?.closest<HTMLElement>(".home-editorial-page");
    if(!hero||!page)return;

    const reduceMotion=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const context=gsap.context(()=>{
      const titleLines=hero.querySelectorAll<HTMLElement>("[data-hero-line]");
      const heroMosaic=hero.querySelector<HTMLElement>("[data-hero-photo]");
      const heroTiles=hero.querySelectorAll<HTMLElement>("[data-hero-tile]");
      const heroImages=hero.querySelectorAll<HTMLImageElement>("[data-hero-tile] img");
      const reveals=page.querySelectorAll<HTMLElement>("[data-home-reveal]");
      const collage=page.querySelectorAll<HTMLElement>("[data-collage]");
      const chapters=page.querySelectorAll<HTMLElement>("[data-home-chapter]");
      const watermark=page.querySelector<HTMLElement>(".home-editorial-metrics__watermark");

      if(reduceMotion){
        gsap.set([...titleLines,...heroTiles,...reveals,...collage,...chapters],{clearProps:"all"});
        return;
      }

      gsap.fromTo(titleLines,
        {opacity:0,y:28},
        {opacity:1,y:0,duration:.9,stagger:.08,ease:"power3.out"},
      );
      if(heroMosaic){
        gsap.fromTo(heroMosaic,
          {opacity:0},
          {opacity:1,duration:.95,ease:"power3.out",delay:.06},
        );
        gsap.fromTo(heroTiles,
          {opacity:0,y:18,scale:.98},
          {opacity:1,y:0,scale:1,duration:.8,stagger:.06,ease:"power3.out",delay:.16},
        );
        gsap.to(heroMosaic,{
          yPercent:-1.5,
          ease:"none",
          scrollTrigger:{
            trigger:hero,
            start:"top top+=72",
            end:"bottom top",
            scrub:1,
          },
        });
      }
      heroImages.forEach((image,index)=>{
        gsap.fromTo(image,{scale:1.01},{
          scale:index%2===0?1.06:1.04,
          ease:"none",
          scrollTrigger:{
            trigger:hero,
            start:"top top+=72",
            end:"bottom top",
            scrub:1,
          },
        });
      });

      reveals.forEach((element,index)=>{
        if(hero.contains(element)){
          gsap.fromTo(element,
            {opacity:0,y:18},
            {opacity:1,y:0,duration:.7,ease:"power3.out",delay:.22+index*.04},
          );
          return;
        }
        gsap.fromTo(element,
          {opacity:0,y:32},
          {
            opacity:1,
            y:0,
            duration:.8,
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
        gsap.fromTo(element,
          {opacity:0,y:22},
          {
            opacity:1,
            y:0,
            duration:.9,
            delay:index*.06,
            ease:"power3.out",
            scrollTrigger:{
              trigger:element,
              start:"top 92%",
              toggleActions:"play none none reverse",
            },
          },
        );
      });

      chapters.forEach((element,index)=>{
        const section=element.parentElement;
        if(!section)return;
        if(hero.contains(element)){
          gsap.fromTo(element,
            {opacity:0,y:-18},
            {opacity:1,y:0,duration:.7,ease:"power3.out",delay:.4},
          );
          return;
        }
        gsap.fromTo(element,
          {opacity:0,y:-22},
          {
            opacity:1,
            y:0,
            duration:.75,
            delay:index*.03,
            ease:"power3.out",
            scrollTrigger:{
              trigger:section,
              start:"top 82%",
              toggleActions:"play none none reverse",
            },
          },
        );
      });

      if(watermark){
        gsap.fromTo(watermark,
          {opacity:.35},
          {
            opacity:.55,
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
  },[heroRef,isLoggedIn,splashReady]);
}
