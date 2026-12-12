import { Component } from '@angular/core';
import { Router, RouterModule } from '@angular/router';

import { AuthService } from '../auth.service';

@Component({
  selector: 'app-public-footer',
  standalone: true,
  imports: [RouterModule],
  templateUrl: './public-footer.component.html',
  styleUrls: ['./public-footer.component.css']
})
export class PublicFooterComponent {
  constructor(
    private readonly authService: AuthService,
    private readonly router: Router
  ) {}

  startCsvImport(): void {
    if (this.authService.isLoggedIn()) {
      void this.router.navigateByUrl('/app/import');
      return;
    }
    void this.router.navigate(['/auth'], { queryParams: { returnUrl: '/app/import' } });
  }
}
