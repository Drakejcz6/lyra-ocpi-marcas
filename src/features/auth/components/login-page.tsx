'use client';

/**
 * Pantalla de Login institucional OCPI.
 * RHF + Zod para validación; errores claros; redirección por rol (en useLogin).
 */
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Building2, Eye, EyeOff, LockKeyhole, ShieldCheck, UserRound } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from '@/components/ui/form';
import { Input } from '@/components/ui/input';
import { APP_META } from '@/shared/config/env';
import { loginSchema, type LoginFormValues } from '@/features/auth/schemas';
import { useLogin } from '@/features/auth/hooks';

const DEMO_ACCOUNTS = [
  { username: 'examinador', role: 'Examinador de Marcas' },
  { username: 'supervisor', role: 'Supervisor' },
  { username: 'admin', role: 'Administrador' },
];

export function LoginPage() {
  const login = useLogin();
  const [showPassword, setShowPassword] = useState(false);

  const form = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { username: '', password: '' },
  });

  const onSubmit = (values: LoginFormValues) => {
    login.mutate(values);
  };

  return (
    <div className="grid min-h-screen bg-background lg:grid-cols-2">
      {/* Panel institucional */}
      <section className="relative hidden flex-col justify-between bg-sidebar p-10 text-sidebar-foreground lg:flex" aria-label="Presentación institucional">
        <div className="flex items-center gap-3">
          <div className="flex size-12 items-center justify-center rounded-xl bg-sidebar-primary text-sidebar-primary-foreground">
            <Building2 className="size-6" aria-hidden />
          </div>
          <div>
            <p className="text-lg font-semibold tracking-tight">{APP_META.institutionShort}</p>
            <p className="text-sm text-sidebar-foreground/80">{APP_META.institution}</p>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <h1 className="text-3xl font-semibold leading-tight tracking-tight">
            Examen sustantivo de marcas asistido por IA
          </h1>
          <p className="text-base leading-relaxed text-sidebar-foreground/80">
            Sistema híbrido de inteligencia artificial con aprendizaje activo para detectar interferencias,
            validar la Clasificación de Niza y agilizar el examen de signos distintivos, siempre bajo
            decisión humana.
          </p>
          <ul className="space-y-3 text-sm text-sidebar-foreground/80">
            <li className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-sidebar-primary" aria-hidden />
              La IA recomienda; el examinador decide.
            </li>
            <li className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-sidebar-primary" aria-hidden />
              Retroalimentación registrada para re-entrenamiento.
            </li>
            <li className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-sidebar-primary" aria-hidden />
              Auditoría completa de decisiones y versiones del modelo.
            </li>
          </ul>
        </div>

        <p className="text-xs text-sidebar-foreground/60">
          {APP_META.systemName} · {APP_META.version}
        </p>
      </section>

      {/* Formulario */}
      <section className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md space-y-6">
          <div className="flex items-center gap-3 lg:hidden">
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary text-primary-foreground">
              <Building2 className="size-5" aria-hidden />
            </div>
            <div>
              <p className="font-semibold tracking-tight">{APP_META.institutionShort}</p>
              <p className="text-xs text-muted-foreground">{APP_META.institution}</p>
            </div>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-xl">Iniciar sesión</CardTitle>
              <CardDescription>Acceda con sus credenciales institucionales.</CardDescription>
            </CardHeader>
            <CardContent>
              <Form {...form}>
                <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
                  <FormField
                    control={form.control}
                    name="username"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Usuario</FormLabel>
                        <FormControl>
                          <div className="relative">
                            <UserRound className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
                            <Input
                              className="pl-9"
                              placeholder="nombre.apellido"
                              autoComplete="username"
                              aria-label="Nombre de usuario"
                              {...field}
                            />
                          </div>
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="password"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Contraseña</FormLabel>
                        <FormControl>
                          <div className="relative">
                            <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
                            <Input
                              className="pl-9 pr-10"
                              type={showPassword ? 'text' : 'password'}
                              placeholder="••••••••"
                              autoComplete="current-password"
                              aria-label="Contraseña"
                              {...field}
                            />
                            <button
                              type="button"
                              className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-2 text-muted-foreground hover:text-foreground"
                              onClick={() => setShowPassword((v) => !v)}
                              aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                            >
                              {showPassword ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
                            </button>
                          </div>
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <Button type="submit" className="w-full" disabled={login.isPending}>
                    {login.isPending ? 'Verificando credenciales…' : 'Entrar'}
                  </Button>
                  {login.isError ? (
                    <p className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive" role="alert">
                      {login.error.message}
                    </p>
                  ) : null}
                </form>
              </Form>
            </CardContent>
          </Card>

          <div className="rounded-lg border bg-muted/40 p-4 text-sm">
            <p className="font-medium">Cuentas de demostración (entorno con datos simulados)</p>
            <ul className="mt-2 space-y-1.5 text-muted-foreground">
              {DEMO_ACCOUNTS.map((account) => (
                <li key={account.username} className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    <code className="rounded bg-background px-1.5 py-0.5 font-mono text-xs text-foreground">{account.username}</code>
                    <span className="mx-1.5">/</span>
                    <code className="rounded bg-background px-1.5 py-0.5 font-mono text-xs text-foreground">ocpi2025</code>
                  </span>
                  <span className="text-xs">{account.role}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}
