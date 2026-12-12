import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import {
  AfterViewInit,
  Component,
  ElementRef,
  EventEmitter,
  Inject,
  NgZone,
  OnDestroy,
  Output,
  PLATFORM_ID,
  ViewChild
} from '@angular/core';
import {
  PUBLIC_SCENE_STORAGE,
  PublicSceneCapabilities,
  PublicScenePolicyResult,
  resolvePublicScenePolicy
} from './public-scene-policy';

export interface PublicSceneState {
  canToggleMotion: boolean;
  enabled: boolean;
  tier: 'static' | 'standard';
  reason: PublicScenePolicyResult['reason'];
}

type ThreeModule = typeof import('three');

const MODEL_ASSETS = [
  { url: 'assets/public-scene/source/quaternius-shipping-container.glb', position: [-0.15, -0.12, 0.04], scale: 1.45, rotationY: -0.22 },
  { url: 'assets/public-scene/source/quaternius-pallet.glb', position: [-0.92, -0.48, 0.43], scale: 0.54, rotationY: 0.58 },
  { url: 'assets/public-scene/source/quaternius-crate.glb', position: [0.86, -0.42, 0.35], scale: 0.42, rotationY: -0.55 }
] as const;

/**
 * Decorative Home-only scene. It has no API client, auth state, telemetry,
 * remote asset, or user-data dependency. If anything fails, its SVG fallback
 * remains visible and the surrounding HTML continues to work.
 */
@Component({
  selector: 'app-public-scene',
  standalone: true,
  templateUrl: './public-scene.component.html',
  styleUrls: ['./public-scene.component.css']
})
export class PublicSceneComponent implements AfterViewInit, OnDestroy {
  @ViewChild('host', { static: true }) host?: ElementRef<HTMLElement>;
  @ViewChild('canvas', { static: true }) canvas?: ElementRef<HTMLCanvasElement>;
  @Output() stateChange = new EventEmitter<PublicSceneState>();

  sceneReady = false;
  private destroyed = false;
  private loadAttempt = 0;
  private visible = false;
  private pageVisible = true;
  private frame?: number;
  private renderer?: import('three').WebGLRenderer;
  private scene?: import('three').Scene;
  private camera?: import('three').PerspectiveCamera;
  private sceneRoot?: import('three').Group;
  private three?: ThreeModule;
  private observer?: IntersectionObserver;
  private resizeObserver?: ResizeObserver;
  private motionQuery?: MediaQueryList;
  private pointerX = 0;
  private pointerY = 0;
  private targetX = 0;
  private targetY = 0;
  private userReducedMotion = false;

  private readonly onPointerMove = (event: PointerEvent): void => {
    const host = this.host?.nativeElement;
    if (!host || !this.sceneReady) return;
    const rect = host.getBoundingClientRect();
    this.targetX = Math.max(-1, Math.min(1, ((event.clientX - rect.left) / rect.width) * 2 - 1));
    this.targetY = Math.max(-1, Math.min(1, ((event.clientY - rect.top) / rect.height) * 2 - 1));
    this.requestRender();
  };

  private readonly onPointerLeave = (): void => {
    this.targetX = 0;
    this.targetY = 0;
    this.requestRender();
  };

  private readonly onVisibilityChange = (): void => {
    this.pageVisible = !this.document.hidden;
    this.syncRenderLoop();
  };

  private readonly onMotionPreferenceChange = (): void => {
    if (this.destroyed) return;

    // Honour an operating-system preference change immediately instead of
    // waiting for a route refresh. This protects people who enable reduced
    // motion while the Home page is already open.
    if (this.motionQuery?.matches) {
      this.disposeScene();
      this.publishState(this.getPolicy());
      return;
    }

    this.zone.runOutsideAngular(() => void this.initialize());
  };

  constructor(
    @Inject(DOCUMENT) private readonly document: Document,
    @Inject(PLATFORM_ID) private readonly platformId: object,
    private readonly zone: NgZone
  ) {}

  ngAfterViewInit(): void {
    if (!isPlatformBrowser(this.platformId)) return;
    this.userReducedMotion = this.readStoredBoolean(PUBLIC_SCENE_STORAGE.reducedMotion);
    this.motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
    this.motionQuery.addEventListener('change', this.onMotionPreferenceChange);
    this.zone.runOutsideAngular(() => void this.initialize());
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    this.loadAttempt += 1;
    this.motionQuery?.removeEventListener('change', this.onMotionPreferenceChange);
    this.motionQuery = undefined;
    this.disposeScene();
  }

  toggleMotion(): void {
    if (!this.supportsVoluntaryToggle()) return;
    this.userReducedMotion = !this.userReducedMotion;
    this.writeStoredBoolean(PUBLIC_SCENE_STORAGE.reducedMotion, this.userReducedMotion);

    if (this.userReducedMotion) {
      this.disposeScene();
      this.publishState(this.getPolicy());
      return;
    }

    this.zone.runOutsideAngular(() => void this.initialize());
  }

  private async initialize(): Promise<void> {
    const policy = this.getPolicy();
    this.publishState(policy);
    if (policy.tier !== 'standard' || this.destroyed || this.sceneReady) return;

    const attempt = ++this.loadAttempt;
    let deadlineHandle: ReturnType<typeof setTimeout> | undefined;
    const deadline = new Promise<never>((_, reject) => {
      deadlineHandle = setTimeout(() => reject(new Error('Scene loading deadline exceeded')), 2000);
    });

    try {
      const [three, loaderModule] = await Promise.race([
        Promise.all([import('three'), import('three/examples/jsm/loaders/GLTFLoader.js')]),
        deadline
      ]);
      if (deadlineHandle) clearTimeout(deadlineHandle);
      if (this.destroyed || attempt !== this.loadAttempt || this.getPolicy().tier !== 'standard') return;

      this.three = three;
      await this.createScene(three, new loaderModule.GLTFLoader(), attempt);
    } catch {
      if (deadlineHandle) clearTimeout(deadlineHandle);
      if (!this.destroyed && attempt === this.loadAttempt) this.publishState({ tier: 'static', reason: 'no-webgl' });
      this.disposeScene();
    }
  }

  private async createScene(
    THREE: ThreeModule,
    loader: { loadAsync(url: string): Promise<{ scene: import('three').Group }> },
    attempt: number
  ): Promise<void> {
    const canvas = this.canvas?.nativeElement;
    const host = this.host?.nativeElement;
    if (!canvas || !host) return;

    // Start the small local-model fetch before WebGL setup. On a slower GPU
    // the renderer can take longer to initialise than these files take to
    // arrive, so doing both together shortens the time to the first 3D frame.
    const modelsPromise = Promise.all(MODEL_ASSETS.map((asset) => loader.loadAsync(asset.url)));
    // FileLoader starts work through the browser's task queue. Yield once so
    // those requests can leave the page before synchronous WebGL setup begins.
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
    if (this.destroyed || attempt !== this.loadAttempt || this.getPolicy().tier !== 'standard') return;

    const renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: false,
      powerPreference: 'low-power',
      preserveDrawingBuffer: false
    });
    renderer.setClearColor(0x000000, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.outputColorSpace = THREE.SRGBColorSpace;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
    camera.position.set(0, 0.72, 5.25);

    const root = new THREE.Group();
    root.name = 'SupplyForge public scene';
    scene.add(root);
    root.add(this.createDecisionField(THREE));
    scene.add(new THREE.HemisphereLight(0xdaf8f5, 0x062331, 2.35));
    const keyLight = new THREE.DirectionalLight(0xf2fffb, 2.1);
    keyLight.position.set(3, 5, 4);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0x57c4d0, 1.15);
    fillLight.position.set(-4, 1.8, 2);
    scene.add(fillLight);

    this.renderer = renderer;
    this.scene = scene;
    this.camera = camera;
    this.sceneRoot = root;
    this.resizeRenderer();
    this.observeLifecycle();

    canvas.addEventListener('webglcontextlost', this.handleContextLoss, { once: true });
    host.addEventListener('pointermove', this.onPointerMove, { passive: true });
    host.addEventListener('pointerleave', this.onPointerLeave, { passive: true });

    const modelGroup = new THREE.Group();
    modelGroup.name = 'Licensed CC0 logistics props';
    root.add(modelGroup);

    // These reviewed props total only about 214 KB and were requested in
    // parallel while WebGL was initialising.
    const models = await modelsPromise;

    for (const [index, gltf] of models.entries()) {
      const asset = MODEL_ASSETS[index];
      if (this.destroyed || attempt !== this.loadAttempt || this.getPolicy().tier !== 'standard') return;

      const object = gltf.scene;
      const box = new THREE.Box3().setFromObject(object);
      const size = box.getSize(new THREE.Vector3());
      const longestSide = Math.max(size.x, size.y, size.z, 0.001);
      const normalizedScale = asset.scale / longestSide;
      object.scale.setScalar(normalizedScale);
      const centeredBox = new THREE.Box3().setFromObject(object);
      const center = centeredBox.getCenter(new THREE.Vector3());
      object.position.set(asset.position[0] - center.x, asset.position[1] - centeredBox.min.y, asset.position[2] - center.z);
      object.rotation.y = asset.rotationY;
      object.traverse((child) => {
        const mesh = child as import('three').Mesh;
        if (!mesh.isMesh) return;
        mesh.castShadow = false;
        mesh.receiveShadow = false;
        mesh.frustumCulled = true;
      });
      modelGroup.add(object);
    }

    if (this.destroyed || attempt !== this.loadAttempt || this.getPolicy().tier !== 'standard') return;
    this.sceneReady = true;
    this.publishState({ tier: 'standard', reason: 'ready' });
    this.syncRenderLoop();
  }

  private createDecisionField(THREE: ThreeModule): import('three').Group {
    const field = new THREE.Group();
    field.position.set(0, -0.68, -0.62);
    field.rotation.x = -0.66;

    const lineMaterial = new THREE.LineBasicMaterial({ color: 0x78d9d1, transparent: true, opacity: 0.24 });
    for (let lineIndex = 0; lineIndex < 7; lineIndex += 1) {
      const points: import('three').Vector3[] = [];
      const z = -1.3 + lineIndex * 0.43;
      for (let step = 0; step <= 34; step += 1) {
        const x = -2.8 + step * 0.165;
        const y = Math.sin(x * 1.35 + lineIndex * 0.58) * 0.08 + Math.cos(x * 2.1 - lineIndex) * 0.025;
        points.push(new THREE.Vector3(x, y, z));
      }
      const geometry = new THREE.BufferGeometry().setFromPoints(points);
      field.add(new THREE.Line(geometry, lineMaterial.clone()));
    }

    const pointGeometry = new THREE.SphereGeometry(0.034, 10, 8);
    const pointMaterial = new THREE.MeshBasicMaterial({ color: 0xbdf8eb, transparent: true, opacity: 0.9 });
    const points = new THREE.InstancedMesh(pointGeometry, pointMaterial, 12);
    const matrix = new THREE.Matrix4();
    for (let index = 0; index < 12; index += 1) {
      const x = -2.25 + (index % 4) * 1.5;
      const z = -0.95 + Math.floor(index / 4) * 0.83;
      matrix.setPosition(x, 0.045, z);
      points.setMatrixAt(index, matrix);
    }
    field.add(points);
    return field;
  }

  private observeLifecycle(): void {
    const host = this.host?.nativeElement;
    if (!host) return;
    this.pageVisible = !this.document.hidden;
    this.document.addEventListener('visibilitychange', this.onVisibilityChange, { passive: true });
    this.observer = new IntersectionObserver((entries) => {
      this.visible = entries.some((entry) => entry.isIntersecting);
      this.syncRenderLoop();
    }, { threshold: 0.08 });
    this.observer.observe(host);

    this.resizeObserver = new ResizeObserver(() => this.resizeRenderer());
    this.resizeObserver.observe(host);
  }

  private resizeRenderer(): void {
    const host = this.host?.nativeElement;
    if (!host || !this.renderer || !this.camera) return;
    const width = Math.max(1, Math.round(host.clientWidth));
    const height = Math.max(1, Math.round(host.clientHeight));
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  private syncRenderLoop(): void {
    if (!this.sceneReady || !this.renderer || !this.scene || !this.camera || !this.sceneRoot || !this.visible || !this.pageVisible) {
      this.stopRenderLoop();
      return;
    }
    this.requestRender();
  }

  /**
   * The scene has no ambient animation. Rendering on demand avoids consuming
   * a frame budget while the visitor is reading copy or the tab is idle.
   */
  private requestRender(): void {
    if (!this.sceneReady || !this.renderer || !this.scene || !this.camera || !this.sceneRoot || !this.visible || !this.pageVisible || this.destroyed) return;
    if (this.frame !== undefined) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = undefined;
      if (!this.sceneReady || !this.visible || !this.pageVisible || this.destroyed || !this.renderer || !this.scene || !this.camera || !this.sceneRoot) return;

      this.pointerX += (this.targetX - this.pointerX) * 0.14;
      this.pointerY += (this.targetY - this.pointerY) * 0.14;
      this.sceneRoot.rotation.y = this.pointerX * 0.075;
      this.sceneRoot.rotation.x = this.pointerY * -0.035;
      this.renderer.render(this.scene, this.camera);

      const isSettling = Math.abs(this.targetX - this.pointerX) > 0.003 || Math.abs(this.targetY - this.pointerY) > 0.003;
      if (isSettling) this.requestRender();
    });
  }

  private stopRenderLoop(): void {
    if (this.frame === undefined) return;
    cancelAnimationFrame(this.frame);
    this.frame = undefined;
  }

  private readonly handleContextLoss = (event: Event): void => {
    event.preventDefault();
    this.writeStoredBoolean(PUBLIC_SCENE_STORAGE.rendererFailure, true);
    this.disposeScene();
    this.publishState({ tier: 'static', reason: 'renderer-failed' });
  };

  private disposeScene(): void {
    this.sceneReady = false;
    this.stopRenderLoop();
    this.observer?.disconnect();
    this.observer = undefined;
    this.resizeObserver?.disconnect();
    this.resizeObserver = undefined;
    this.document.removeEventListener('visibilitychange', this.onVisibilityChange);
    this.host?.nativeElement.removeEventListener('pointermove', this.onPointerMove);
    this.host?.nativeElement.removeEventListener('pointerleave', this.onPointerLeave);
    this.canvas?.nativeElement.removeEventListener('webglcontextlost', this.handleContextLoss);

    if (this.sceneRoot) this.disposeObjectResources(this.sceneRoot);
    this.renderer?.renderLists.dispose();
    this.renderer?.dispose();
    this.renderer?.forceContextLoss();
    this.renderer = undefined;
    this.scene = undefined;
    this.camera = undefined;
    this.sceneRoot = undefined;
  }

  private disposeObjectResources(root: import('three').Object3D): void {
    const disposedMaterials = new Set<import('three').Material>();
    root.traverse((child) => {
      const mesh = child as import('three').Mesh;
      if (!mesh.isMesh) return;
      mesh.geometry?.dispose();
      const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const material of materials) {
        if (!material || disposedMaterials.has(material)) continue;
        disposedMaterials.add(material);
        for (const value of Object.values(material)) {
          const texture = value as import('three').Texture & { isTexture?: boolean };
          if (texture?.isTexture) texture.dispose();
        }
        material.dispose();
      }
    });
  }

  private getPolicy(): PublicScenePolicyResult {
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const saveData = Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData);
    const finePointerDesktop = window.matchMedia('(min-width: 900px) and (hover: hover) and (pointer: fine)').matches;
    const previousRendererFailure = this.readStoredBoolean(PUBLIC_SCENE_STORAGE.rendererFailure);
    const skipWebGlProbe = prefersReducedMotion || this.userReducedMotion || saveData || !finePointerDesktop || previousRendererFailure;
    const capabilities: PublicSceneCapabilities = {
      // Do not even create a WebGL probe for the static/reduced paths.
      hasWebGl: skipWebGlProbe ? true : this.hasWebGl(),
      prefersReducedMotion,
      userReducedMotion: this.userReducedMotion,
      saveData,
      finePointerDesktop,
      previousRendererFailure
    };
    return resolvePublicScenePolicy(capabilities);
  }

  private supportsVoluntaryToggle(): boolean {
    if (!isPlatformBrowser(this.platformId)) return false;
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const saveData = Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData);
    const finePointerDesktop = window.matchMedia('(min-width: 900px) and (hover: hover) and (pointer: fine)').matches;
    const previousRendererFailure = this.readStoredBoolean(PUBLIC_SCENE_STORAGE.rendererFailure);
    if (prefersReducedMotion || saveData || !finePointerDesktop || previousRendererFailure) return false;
    const policyWithoutPreference = resolvePublicScenePolicy({
      hasWebGl: this.hasWebGl(),
      prefersReducedMotion,
      userReducedMotion: false,
      saveData,
      finePointerDesktop,
      previousRendererFailure
    });
    return policyWithoutPreference.tier === 'standard';
  }

  private hasWebGl(): boolean {
    try {
      const probe = this.document.createElement('canvas');
      return Boolean(probe.getContext('webgl2', { failIfMajorPerformanceCaveat: true }) || probe.getContext('webgl', { failIfMajorPerformanceCaveat: true }));
    } catch {
      return false;
    }
  }

  private publishState(policy: PublicScenePolicyResult): void {
    const state: PublicSceneState = {
      tier: policy.tier,
      reason: policy.reason,
      enabled: policy.tier === 'standard' && this.sceneReady,
      canToggleMotion: this.supportsVoluntaryToggle()
    };
    this.zone.run(() => this.stateChange.emit(state));
  }

  private readStoredBoolean(key: string): boolean {
    try {
      return window.localStorage.getItem(key) === 'true';
    } catch {
      return false;
    }
  }

  private writeStoredBoolean(key: string, value: boolean): void {
    try {
      window.localStorage.setItem(key, String(value));
    } catch {
      // Storage can be disabled; the current session still honours the choice.
    }
  }
}
