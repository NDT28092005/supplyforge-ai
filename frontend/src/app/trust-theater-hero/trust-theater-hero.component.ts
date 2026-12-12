import { CommonModule, isPlatformBrowser } from '@angular/common';
import { AfterViewInit, Component, ElementRef, Inject, OnDestroy, PLATFORM_ID, ViewChild } from '@angular/core';
import { Router } from '@angular/router';
import { gsap } from 'gsap';

import { AuthService } from '../auth.service';
import { PublicFooterComponent } from '../public-shell/public-footer.component';
import { PublicSceneComponent, PublicSceneState } from '../public-scene/public-scene.component';

@Component({
  selector: 'app-trust-theater-hero',
  standalone: true,
  imports: [CommonModule, PublicSceneComponent, PublicFooterComponent],
  templateUrl: './trust-theater-hero.component.html',
  styleUrls: ['./trust-theater-hero.component.css']
})
export class TrustTheaterHeroComponent implements AfterViewInit, OnDestroy {
  @ViewChild('pageRoot', { static: true }) pageRoot?: ElementRef<HTMLElement>;
  @ViewChild(PublicSceneComponent) publicScene?: PublicSceneComponent;

  sceneState: PublicSceneState = {
    canToggleMotion: false,
    enabled: false,
    tier: 'static',
    reason: 'small-or-coarse-device'
  };
  private motionMedia?: gsap.MatchMedia;

  constructor(
    private readonly authService: AuthService,
    private readonly router: Router,
    @Inject(PLATFORM_ID) private readonly platformId: object
  ) {}

  ngAfterViewInit(): void {
    const root = this.pageRoot?.nativeElement;
    if (!root || !isPlatformBrowser(this.platformId)) return;

    this.motionMedia = gsap.matchMedia();
    this.motionMedia.add(
      { reduceMotion: '(prefers-reduced-motion: reduce)' },
      (context) => {
        const { reduceMotion } = context.conditions as { reduceMotion: boolean };
        if (reduceMotion) return undefined;

        const timeline = gsap.timeline({ defaults: { ease: 'power3.out' } });
        timeline
          .fromTo('[data-home-motion="intro"]', { autoAlpha: 0, y: 18 }, { autoAlpha: 1, y: 0, duration: 0.55 })
          .fromTo('[data-home-motion="actions"]', { autoAlpha: 0, y: 12 }, { autoAlpha: 1, y: 0, duration: 0.34 }, '-=0.2')
          .fromTo('[data-home-motion="scene"]', { autoAlpha: 0, x: 18 }, { autoAlpha: 1, x: 0, duration: 0.62 }, '-=0.42')
          .fromTo('[data-home-motion="steps"]', { autoAlpha: 0, y: 14 }, { autoAlpha: 1, y: 0, duration: 0.42 }, '-=0.22');
        return () => timeline.kill();
      },
      root
    );
  }

  ngOnDestroy(): void {
    this.motionMedia?.revert();
  }

  startCsvImport(): void {
    if (this.authService.isLoggedIn()) {
      void this.router.navigateByUrl('/app/import');
      return;
    }
    void this.router.navigate(['/auth'], { queryParams: { returnUrl: '/app/import' } });
  }

  scrollToProcess(): void {
    const process = this.pageRoot?.nativeElement.querySelector<HTMLElement>('#how-it-works');
    if (!process || !isPlatformBrowser(this.platformId)) return;
    process.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
      block: 'start'
    });
  }

  toggleSceneMotion(): void {
    this.publicScene?.toggleMotion();
  }

  onSceneStateChange(state: PublicSceneState): void {
    this.sceneState = state;
  }
}
