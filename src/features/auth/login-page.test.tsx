/**
 * Tests de la pantalla de Login institucional.
 *
 * Se mockea el Adapter (`@/shared/api`) para controlar el resultado del
 * login; `useLogin` (mutación real) gestiona sesión + redirección por rol:
 *   - EXAMINER / SUPERVISOR → ruta "/" (panel del examinador)
 *   - ADMIN → "/admin/monitoring"
 * La navegación es real (hash router), por lo que se verifica
 * `window.location.hash`. El mensaje de error mostrado es el del backend:
 * `useLogin` normaliza el error y la mutación lo expone (ApiError pasa tal cual).
 */
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import { LoginPage } from '@/features/auth/components/login-page';
import { ApiError } from '@/shared/api/api-error';
import { buildLoginResponse, buildUser } from '@/test/factories';
import { renderWithProviders } from '@/test/helpers/render-with-providers';
import type { LoginPayload, LoginResponse } from '@/shared/types';

const api = vi.hoisted(() => ({
  login: vi.fn<(payload: LoginPayload) => Promise<LoginResponse>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({ auth: { login: api.login } }),
}));

const USERNAME_LABEL = 'Nombre de usuario';
const PASSWORD_LABEL = 'Contraseña';
const SUBMIT_NAME = 'Entrar';

async function submitLogin(username: string, password: string): Promise<void> {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(USERNAME_LABEL), username);
  await user.type(screen.getByLabelText(PASSWORD_LABEL), password);
  await user.click(screen.getByRole('button', { name: SUBMIT_NAME }));
}

beforeEach(() => {
  api.login.mockReset();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('LoginPage — validaciones y redirección por rol', () => {
  it('valida el formulario y no llama a la API con campos vacíos', async () => {
    renderWithProviders(<LoginPage />);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: SUBMIT_NAME }));

    expect(await screen.findByText('El usuario debe tener al menos 3 caracteres.')).toBeInTheDocument();
    expect(screen.getByText('La contraseña debe tener al menos 6 caracteres.')).toBeInTheDocument();
    expect(api.login).not.toHaveBeenCalled();
  });

  it('muestra el mensaje de error del backend con credenciales inválidas', async () => {
    api.login.mockRejectedValue(new ApiError('UNAUTHORIZED', 'Usuario o contraseña incorrectos.', 401));
    renderWithProviders(<LoginPage />);

    await submitLogin('examinador', 'clave-invalida');

    expect(await screen.findByRole('alert')).toHaveTextContent('Usuario o contraseña incorrectos.');
    expect(api.login).toHaveBeenCalledWith({ username: 'examinador', password: 'clave-invalida' });
  });

  it('redirige al panel del examinador tras un login EXAMINER correcto', async () => {
    api.login.mockResolvedValue(buildLoginResponse({ user: buildUser() }));
    renderWithProviders(<LoginPage />);

    await submitLogin('examinador', 'ocpi2025');

    await vi.waitFor(() => expect(window.location.hash).toBe('#/'));
  });

  it('redirige al panel del examinador tras un login SUPERVISOR correcto', async () => {
    api.login.mockResolvedValue(
      buildLoginResponse({
        user: buildUser({ id: 'usr-002', username: 'supervisor', role: 'SUPERVISOR', firstName: 'Ernesto' }),
      }),
    );
    renderWithProviders(<LoginPage />);

    await submitLogin('supervisor', 'ocpi2025');

    await vi.waitFor(() => expect(window.location.hash).toBe('#/'));
  });

  it('redirige a la consola de monitoreo tras un login ADMIN correcto', async () => {
    api.login.mockResolvedValue(
      buildLoginResponse({
        user: buildUser({ id: 'usr-003', username: 'admin', role: 'ADMIN', firstName: 'Dayana' }),
      }),
    );
    renderWithProviders(<LoginPage />);

    await submitLogin('admin', 'ocpi2025');

    await vi.waitFor(() => expect(window.location.hash).toBe('#/admin/monitoring'));
  });

  it('deshabilita el envío mientras se verifican las credenciales', async () => {
    api.login.mockReturnValue(new Promise<LoginResponse>(() => undefined));
    renderWithProviders(<LoginPage />);

    await submitLogin('examinador', 'ocpi2025');

    const submit = screen.getByRole('button', { name: 'Verificando credenciales…' });
    expect(submit).toBeDisabled();
    expect(api.login).toHaveBeenCalledTimes(1);
  });
});
