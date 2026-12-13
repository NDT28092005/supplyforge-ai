import { Component, Output, EventEmitter, Input, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, ActivatedRoute } from '@angular/router';
import { ApiService } from '../api.service';
import { AuthService } from '../auth.service';

@Component({
  selector: 'app-auth-page',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './auth-page.component.html',
  styleUrls: ['./auth-page.component.css']
})
export class AuthPageComponent implements OnInit {
  @Input() initialTab: 'login' | 'register' | 'verify' | 'forgot_password' | 'reset_password' = 'login';
  @Output() loginSuccess = new EventEmitter<{ name: string; email: string; storeName?: string }>();
  @Output() demoLogin = new EventEmitter<void>();
  @Output() googleLogin = new EventEmitter<void>();
  @Output() goBack = new EventEmitter<void>();

  activeTab: 'login' | 'register' | 'verify' | 'forgot_password' | 'reset_password' = 'login';
  loading = false;
  showPassword = false;
  successMessage = '';
  errorMessage = '';

  registeredEmail = '';
  verificationCode = '';
  devVerificationCode = '';
  localMode = false;
  googleLoginEnabled = false;
  private googleClientId = '';

  resetEmail = '';
  resetCode = '';
  devResetCode = '';
  newPassword = '';
  confirmNewPassword = '';
  private returnUrl = '/app/dashboard';

  loginForm = {
    email: '',
    password: '',
    rememberMe: true
  };

  registerForm = {
    fullName: '',
    storeName: '',
    email: '',
    phone: '',
    password: '',
    confirmPassword: ''
  };

  constructor(
    private apiService: ApiService,
    private authService: AuthService,
    private router: Router,
    private route: ActivatedRoute
  ) { }

  ngOnInit(): void {
    const qTab = this.route.snapshot.queryParams['tab'] || this.route.snapshot.queryParams['mode'];
    const requestedReturnUrl = this.route.snapshot.queryParams['returnUrl'];
    if (typeof requestedReturnUrl === 'string' && requestedReturnUrl.startsWith('/app/')) {
      this.returnUrl = requestedReturnUrl;
    }
    if (this.route.snapshot.queryParams['reason'] === 'session_expired') {
      this.errorMessage = 'Phiên làm việc đã kết thúc. Vui lòng đăng nhập lại để tiếp tục thao tác.';
    }
    if (qTab === 'register' || qTab === 'login' || qTab === 'verify' || qTab === 'forgot_password' || qTab === 'reset_password') {
      this.activeTab = qTab;
    } else {
      this.activeTab = this.initialTab;
    }

    const openLocalDemo = this.route.snapshot.queryParams['localDemo'] === '1';
    this.apiService.getRuntimeConfiguration().subscribe({
      next: (config: any) => {
        const runtime = config?.runtime || {};
        this.localMode = runtime.local_mode === true;
        this.googleLoginEnabled = runtime.google_oauth_enabled === true;
        this.googleClientId = runtime.google_client_id || '';

        // The installer uses this URL only for a fresh local run.  It reaches
        // the populated demonstration workspace without exposing credentials
        // or requiring an external sign-in provider.
        if (openLocalDemo && this.localMode) {
          this.onDemoLogin();
        }
      },
      error: () => {
        // Local email/password sign-in remains usable if the optional
        // capability endpoint is temporarily unavailable.
        this.googleLoginEnabled = false;
      }
    });
  }

  switchTab(tab: 'login' | 'register' | 'verify' | 'forgot_password' | 'reset_password'): void {
    this.activeTab = tab;
    this.errorMessage = '';
    this.successMessage = '';
  }

  togglePasswordVisibility(): void {
    this.showPassword = !this.showPassword;
  }

  onLogin(): void {
    this.errorMessage = '';
    this.successMessage = '';
    if (!this.loginForm.email || !this.loginForm.password) {
      this.errorMessage = 'Vui lòng nhập đầy đủ email và mật khẩu.';
      return;
    }

    if (!this.isValidEmail(this.loginForm.email)) {
      this.errorMessage = 'Email không đúng định dạng. Vui lòng kiểm tra lại.';
      return;
    }

    this.loading = true;

    this.apiService.loginUser(this.loginForm.email, this.loginForm.password).subscribe({
      next: (res: any) => {
        this.loading = false;
        const token = res.access_token || res.token;
        if (token) {
          this.authService.setSession(token, res.refresh_token);
        }
        const userName = res.user?.name || res.user?.display_name || this.loginForm.email.split('@')[0];
        const userObj = {
          name: userName,
          email: res.user?.email || this.loginForm.email
        };
        this.authService.setCurrentUser(userObj);
        this.loginSuccess.emit(userObj);
        this.router.navigateByUrl(this.returnUrl);
      },
      error: (err: any) => {
        this.loading = false;
        if (err.error?.code === 'EMAIL_NOT_VERIFIED') {
          this.registeredEmail = err.error?.email || this.loginForm.email;
          this.errorMessage = err.error?.error || 'Tài khoản chưa được xác thực. Vui lòng nhập mã xác thực email.';
          this.activeTab = 'verify';
          return;
        }
        this.errorMessage = err.error?.error || 'Email hoặc mật khẩu không chính xác.';
      }
    });
  }

  onRegister(): void {
    this.errorMessage = '';
    this.successMessage = '';

    if (!this.registerForm.fullName || !this.registerForm.email || !this.registerForm.password) {
      this.errorMessage = 'Vui lòng điền đầy đủ họ tên, email và mật khẩu.';
      return;
    }

    if (!this.isValidEmail(this.registerForm.email)) {
      this.errorMessage = 'Email không đúng định dạng. Vui lòng kiểm tra lại.';
      return;
    }

    if (this.registerForm.password.length < 8) {
      this.errorMessage = 'Mật khẩu phải có ít nhất 8 ký tự, bao gồm chữ cái và chữ số.';
      return;
    }

    if (this.registerForm.password !== this.registerForm.confirmPassword) {
      this.errorMessage = 'Mật khẩu xác nhận không khớp. Vui lòng nhập lại.';
      return;
    }

    if (this.registerForm.phone && !this.isValidPhone(this.registerForm.phone)) {
      this.errorMessage = 'Số điện thoại không hợp lệ (tối thiểu 9 số).';
      return;
    }

    this.loading = true;
    const shopName = this.registerForm.storeName || this.registerForm.fullName;

    this.apiService.registerUser(
      this.registerForm.email,
      this.registerForm.password,
      shopName,
      this.registerForm.phone
    ).subscribe({
      next: (res: any) => {
        this.loading = false;
        if (res.email_verification_required === false) {
          this.signInNewLocalUser();
          return;
        }
        this.registeredEmail = this.registerForm.email;
        this.devVerificationCode = res.verification_code || '';
        this.successMessage = res.message || 'Đăng ký thành công! Vui lòng kiểm tra mã xác thực email.';
        this.activeTab = 'verify';
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Đăng ký thất bại. Email hoặc SĐT có thể đã được sử dụng.';
      }
    });
  }

  onVerifyCode(): void {
    this.errorMessage = '';
    this.successMessage = '';

    if (!this.registeredEmail) {
      this.errorMessage = 'Thiếu thông tin email. Vui lòng thử đăng nhập hoặc đăng ký lại.';
      return;
    }

    if (!this.verificationCode || this.verificationCode.trim().length < 32) {
      this.errorMessage = 'Vui lòng dán đầy đủ mã xác thực được gửi đến email.';
      return;
    }

    this.loading = true;

    this.apiService.verifyEmail(this.registeredEmail, this.verificationCode.trim()).subscribe({
      next: (res: any) => {
        this.loading = false;
        const token = res.access_token || res.token;
        if (token) {
          this.authService.setSession(token, res.refresh_token);
        }

        const userName = res.user?.name || res.user?.display_name || this.registerForm.fullName || this.registeredEmail.split('@')[0];
        const userObj = {
          name: userName,
          email: res.user?.email || this.registeredEmail
        };

        this.authService.setCurrentUser(userObj);
        this.successMessage = 'Kích hoạt tài khoản thành công! Đang chuyển hướng...';
        this.loginSuccess.emit(userObj);

        setTimeout(() => {
          this.router.navigateByUrl(this.returnUrl);
        }, 600);
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Mã xác thực không hợp lệ hoặc đã hết hạn.';
      }
    });
  }

  onResendCode(): void {
    if (!this.registeredEmail) return;
    this.loading = true;
    this.errorMessage = '';
    this.successMessage = '';

    this.apiService.resendVerification(this.registeredEmail).subscribe({
      next: (res: any) => {
        this.loading = false;
        if (res.verification_code) {
          this.devVerificationCode = res.verification_code;
        }
        this.successMessage = res.message || 'Đã gửi lại mã xác thực thành công.';
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Không thể gửi lại mã. Vui lòng thử lại sau.';
      }
    });
  }

  onDemoLogin(): void {
    this.authService.rememberPostLoginRedirect(this.returnUrl);
    this.apiService.loginUser('demo@supplyforge.local', 'demo123').subscribe({
      next: (res: any) => {
        const token = res.access_token || res.token;
        if (token) {
          this.authService.setSession(token, res.refresh_token);
        }
        this.demoLogin.emit();
        this.router.navigateByUrl(this.returnUrl);
      },
      error: () => {
        this.errorMessage = 'Không thể mở dữ liệu mẫu. Hãy chờ hệ thống khởi tạo xong rồi thử lại.';
      }
    });
  }

  onGoogleLogin(): void {
    if (!this.googleLoginEnabled || !this.googleClientId) {
      this.errorMessage = 'Đăng nhập Google chưa được cấu hình cho môi trường này. Hãy dùng email hoặc dữ liệu mẫu.';
      return;
    }
    this.authService.rememberPostLoginRedirect(this.returnUrl);
    const googleWin = window as any;
    if (typeof googleWin !== 'undefined' && googleWin.google?.accounts?.id) {
      googleWin.google.accounts.id.initialize({
        client_id: this.googleClientId,
        callback: (response: any) => this.handleGoogleCredentialResponse(response)
      });
      googleWin.google.accounts.id.prompt((notification: any) => {
        if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
          this.triggerGoogleRedirectFallback();
        }
      });
    } else {
      this.triggerGoogleRedirectFallback();
    }
  }

  private triggerGoogleRedirectFallback(): void {
    const clientId = this.googleClientId;
    const redirectUri = `${this.apiService.getApiUrl()}/api/auth/google/callback`;
    const scope = 'openid email profile';
    const nonce = 'supplyforge_' + Date.now();

    const googleAuthUrl = `https://accounts.google.com/o/oauth2/v2/auth?` +
      `client_id=${encodeURIComponent(clientId)}&` +
      `redirect_uri=${encodeURIComponent(redirectUri)}&` +
      `response_type=id_token&` +
      `scope=${encodeURIComponent(scope)}&` +
      `nonce=${encodeURIComponent(nonce)}&` +
      `response_mode=form_post&` +
      `prompt=select_account`;

    console.info(`[Google OAuth] Redirecting browser to Google OAuth: ${googleAuthUrl}`);
    window.location.href = googleAuthUrl;
  }

  private signInNewLocalUser(): void {
    this.loading = true;
    this.apiService.loginUser(this.registerForm.email, this.registerForm.password).subscribe({
      next: (res: any) => {
        this.loading = false;
        const token = res.access_token || res.token;
        if (token) this.authService.setSession(token, res.refresh_token);
        const userObj = {
          name: res.user?.name || this.registerForm.fullName || this.registerForm.email.split('@')[0],
          email: res.user?.email || this.registerForm.email,
        };
        this.authService.setCurrentUser(userObj);
        this.loginSuccess.emit(userObj);
        this.router.navigateByUrl(this.returnUrl);
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Đã tạo tài khoản nhưng chưa thể đăng nhập. Vui lòng thử lại.';
      }
    });
  }

  private handleGoogleCredentialResponse(response: any): void {
    if (!response || !response.credential) return;
    this.loading = true;
    this.apiService.completeGoogleLogin(response.credential).subscribe({
      next: (res: any) => {
        this.loading = false;
        const token = res.access_token || res.token;
        if (token) {
          this.authService.setSession(token, res.refresh_token);
        }
        const userName = res.user?.name || res.user?.email?.split('@')[0] || 'Google User';
        const userObj = {
          name: userName,
          email: res.user?.email
        };
        this.authService.setCurrentUser(userObj);
        this.loginSuccess.emit(userObj);
        this.router.navigateByUrl(this.returnUrl);
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Xác thực Google không thành công.';
      }
    });
  }

  onFacebookLogin(): void {
    this.onGoogleLogin();
  }

  onGoBack(): void {
    this.goBack.emit();
    this.router.navigate(['/']);
  }

  onForgotPassword(): void {
    this.errorMessage = '';
    this.successMessage = '';
    if (!this.resetEmail || !this.isValidEmail(this.resetEmail)) {
      this.errorMessage = 'Vui lòng nhập địa chỉ email hợp lệ.';
      return;
    }

    this.loading = true;

    this.apiService.forgotPassword(this.resetEmail).subscribe({
      next: (res: any) => {
        this.loading = false;
        this.devResetCode = res.dev_reset_code || '';
        this.successMessage = res.message || 'Mã khôi phục đã được gửi tới email của bạn.';
        this.activeTab = 'reset_password';
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Không tìm thấy tài khoản với email này.';
      }
    });
  }

  onResetPassword(): void {
    this.errorMessage = '';
    this.successMessage = '';

    if (!this.resetEmail || !this.resetCode || !this.newPassword) {
      this.errorMessage = 'Vui lòng điền đầy đủ email, mã xác nhận và mật khẩu mới.';
      return;
    }

    if (this.newPassword.length < 6) {
      this.errorMessage = 'Mật khẩu mới phải có ít nhất 6 ký tự.';
      return;
    }

    if (this.newPassword !== this.confirmNewPassword) {
      this.errorMessage = 'Mật khẩu xác nhận không khớp. Vui lòng nhập lại.';
      return;
    }

    this.loading = true;

    this.apiService.resetPassword(this.resetEmail, this.resetCode.trim(), this.newPassword).subscribe({
      next: (res: any) => {
        this.loading = false;
        this.successMessage = res.message || 'Đặt lại mật khẩu thành công! Vui lòng đăng nhập bằng mật khẩu mới.';
        this.loginForm.email = this.resetEmail;
        this.loginForm.password = '';
        this.activeTab = 'login';
      },
      error: (err: any) => {
        this.loading = false;
        this.errorMessage = err.error?.error || 'Mã xác nhận khôi phục không chính xác hoặc đã hết hạn.';
      }
    });
  }

  private isValidEmail(email: string): boolean {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
  }

  private isValidPhone(phone: string): boolean {
    return /^[0-9]{9,15}$/.test(phone.replace(/[\s\-\+]/g, ''));
  }
}
