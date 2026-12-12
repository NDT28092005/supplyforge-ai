export type PublicSceneTier = 'static' | 'standard';

export interface PublicSceneCapabilities {
  hasWebGl: boolean;
  prefersReducedMotion: boolean;
  userReducedMotion: boolean;
  saveData: boolean;
  finePointerDesktop: boolean;
  previousRendererFailure: boolean;
}

export interface PublicScenePolicyResult {
  tier: PublicSceneTier;
  reason:
    | 'ready'
    | 'no-webgl'
    | 'reduced-motion'
    | 'save-data'
    | 'small-or-coarse-device'
    | 'renderer-failed';
}

export const PUBLIC_SCENE_STORAGE = {
  reducedMotion: 'sf_public_scene_reduce_motion',
  rendererFailure: 'sf_public_scene_renderer_failed'
} as const;

/**
 * This function deliberately accepts plain inputs so scene eligibility can be
 * tested without the browser, renderer, API client, or authentication state.
 */
export function resolvePublicScenePolicy(capabilities: PublicSceneCapabilities): PublicScenePolicyResult {
  if (capabilities.previousRendererFailure) return { tier: 'static', reason: 'renderer-failed' };
  if (!capabilities.hasWebGl) return { tier: 'static', reason: 'no-webgl' };
  if (capabilities.prefersReducedMotion || capabilities.userReducedMotion) {
    return { tier: 'static', reason: 'reduced-motion' };
  }
  if (capabilities.saveData) return { tier: 'static', reason: 'save-data' };
  if (!capabilities.finePointerDesktop) return { tier: 'static', reason: 'small-or-coarse-device' };
  return { tier: 'standard', reason: 'ready' };
}
