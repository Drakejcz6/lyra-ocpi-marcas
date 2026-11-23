'use client';

/**
 * Página de Usuarios y Roles (solo Administrador): alta, edición, activación
 * y eliminación de cuentas, con búsqueda debounced y protección del propio
 * usuario autenticado.
 */
import { useEffect, useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Pencil, Search, Trash2, UserPlus, UsersRound } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Form, FormControl, FormDescription, FormField, FormItem, FormLabel, FormMessage } from '@/components/ui/form';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Switch } from '@/components/ui/switch';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { DataTable } from '@/shared/ui/data-table';
import { PageHeader, ToneBadge } from '@/shared/ui/bits';
import { useDebounce } from '@/shared/hooks/use-debounce';
import { formatDate, fullName } from '@/shared/lib/format';
import { ROLE_SHORT_LABELS } from '@/shared/lib/rbac';
import { normalizeError } from '@/shared/api/api-error';
import { useAuthStore } from '@/features/auth/auth-store';
import { useCreateUser, useDeleteUser, useUpdateUser, useUsers } from '@/features/users/hooks';
import { userFormSchema, type UserFormValues } from '@/features/users/schemas';
import type { Role, User } from '@/shared/types';

type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

const ROLE_TONES: Record<Role, BadgeTone> = {
  ADMIN: 'violet',
  SUPERVISOR: 'warning',
  EXAMINER: 'info',
};

const ROLE_SELECT_OPTIONS: Role[] = ['EXAMINER', 'SUPERVISOR', 'ADMIN'];

const ROLE_SELECT_LABELS: Record<Role, string> = {
  EXAMINER: 'Examinador',
  SUPERVISOR: 'Supervisor',
  ADMIN: 'Administrador',
};

/* ------------------------- Diálogo crear/editar -------------------------- */

interface UserFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Usuario a editar; undefined para crear uno nuevo. */
  user?: User;
}

function UserFormDialog({ open, onOpenChange, user }: UserFormDialogProps) {
  const create = useCreateUser();
  const update = useUpdateUser();

  const form = useForm<UserFormValues>({
    resolver: zodResolver(userFormSchema),
    defaultValues: { username: '', firstName: '', lastName: '', email: '', role: 'EXAMINER', password: '', isActive: true },
  });

  const isEdit = Boolean(user);
  const isPending = create.isPending || update.isPending;

  // Resetea el formulario al abrir (creación limpia o valores del usuario).
  useEffect(() => {
    if (!open) return;
    form.reset(
      user
        ? {
            username: user.username,
            firstName: user.firstName,
            lastName: user.lastName,
            email: user.email,
            role: user.role,
            password: '',
            isActive: user.isActive,
          }
        : { username: '', firstName: '', lastName: '', email: '', role: 'EXAMINER', password: '', isActive: true },
    );
  }, [open, user, form]);

  const onSubmit = (values: UserFormValues) => {
    const password = values.password || undefined;
    if (user) {
      update.mutate({ id: user.id, ...values, password }, { onSuccess: () => onOpenChange(false) });
    } else {
      create.mutate({ ...values, password }, { onSuccess: () => onOpenChange(false) });
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (!isPending ? onOpenChange(next) : undefined)}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{isEdit ? `Editar usuario ${user?.username ?? ''}` : 'Nuevo usuario'}</DialogTitle>
          <DialogDescription>
            {isEdit
              ? 'Modifique los datos de la cuenta. El nombre de usuario no puede cambiarse.'
              : 'Complete los datos para crear una cuenta de acceso al sistema.'}
          </DialogDescription>
        </DialogHeader>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4" noValidate>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <FormField
                control={form.control}
                name="username"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Usuario</FormLabel>
                    <FormControl>
                      <Input placeholder="j.perez" autoComplete="username" disabled={isEdit} {...field} />
                    </FormControl>
                    {!isEdit ? (
                      <FormDescription>Solo letras, números, punto, guion y guion bajo.</FormDescription>
                    ) : null}
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="role"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Rol</FormLabel>
                    <Select onValueChange={field.onChange} value={field.value}>
                      <FormControl>
                        <SelectTrigger aria-label="Rol del usuario">
                          <SelectValue placeholder="Seleccione el rol" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {ROLE_SELECT_OPTIONS.map((role) => (
                          <SelectItem key={role} value={role}>
                            {ROLE_SELECT_LABELS[role]}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="firstName"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Nombre</FormLabel>
                    <FormControl>
                      <Input autoComplete="given-name" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="lastName"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Apellidos</FormLabel>
                    <FormControl>
                      <Input autoComplete="family-name" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="email"
                render={({ field }) => (
                  <FormItem className="sm:col-span-2">
                    <FormLabel>Correo electrónico</FormLabel>
                    <FormControl>
                      <Input type="email" placeholder="nombre@ocpi.cu" autoComplete="email" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="password"
                render={({ field }) => (
                  <FormItem className="sm:col-span-2">
                    <FormLabel>Contraseña</FormLabel>
                    <FormControl>
                      <Input
                        type="password"
                        placeholder={isEdit ? 'Dejar vacío para no cambiar' : 'Mínimo 8 caracteres'}
                        autoComplete="new-password"
                        {...field}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>

            <FormField
              control={form.control}
              name="isActive"
              render={({ field }) => (
                <FormItem className="flex flex-row items-center justify-between rounded-lg border p-3">
                  <div className="space-y-0.5">
                    <FormLabel>Cuenta activa</FormLabel>
                    <FormDescription>Las cuentas inactivas no pueden iniciar sesión.</FormDescription>
                  </div>
                  <FormControl>
                    <Switch checked={field.value} onCheckedChange={field.onChange} aria-label="Cuenta activa" />
                  </FormControl>
                </FormItem>
              )}
            />

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={isPending}>
                Cancelar
              </Button>
              <Button type="submit" disabled={isPending} aria-label="Guardar usuario">
                {isPending ? 'Guardando…' : 'Guardar'}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------ Página ----------------------------------- */

/** Página de gestión de usuarios y roles. */
export function UsersPage() {
  const [search, setSearch] = useState('');
  const debouncedSearch = useDebounce(search, 400);
  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState<User | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<User | null>(null);

  const authUser = useAuthStore((state) => state.user);
  const { data, isLoading, isError, error, refetch } = useUsers(debouncedSearch);
  const update = useUpdateUser();
  const remove = useDeleteUser();

  const rows = data?.results ?? [];

  const columns: ColumnDef<User, unknown>[] = [
    {
      accessorKey: 'username',
      header: 'Usuario',
      cell: ({ row }) => (
        <div className="min-w-0">
          <p className="font-mono text-sm">{row.original.username}</p>
          <p className="truncate font-medium">{fullName(row.original)}</p>
        </div>
      ),
    },
    {
      accessorKey: 'email',
      header: 'Correo',
      cell: ({ row }) => <span className="text-sm text-muted-foreground">{row.original.email}</span>,
    },
    {
      accessorKey: 'role',
      header: 'Rol',
      cell: ({ row }) => (
        <ToneBadge tone={ROLE_TONES[row.original.role]}>{ROLE_SHORT_LABELS[row.original.role]}</ToneBadge>
      ),
    },
    {
      accessorKey: 'isActive',
      header: 'Activo',
      cell: ({ row }) => {
        const isSelf = row.original.id === authUser?.id;
        return (
          <Switch
            checked={row.original.isActive}
            onCheckedChange={(checked) => update.mutate({ id: row.original.id, isActive: checked })}
            aria-label={`Activar o desactivar a ${row.original.username}`}
            title={isSelf ? 'No puede modificar su propio usuario' : undefined}
            disabled={update.isPending || isSelf}
          />
        );
      },
    },
    {
      accessorKey: 'lastLoginAt',
      header: 'Último acceso',
      cell: ({ row }) => (
        <span className="whitespace-nowrap tabular-nums text-sm text-muted-foreground">
          {row.original.lastLoginAt ? formatDate(row.original.lastLoginAt) : 'Nunca'}
        </span>
      ),
    },
    {
      id: 'actions',
      header: 'Acciones',
      cell: ({ row }) => {
        const user = row.original;
        const isSelf = user.id === authUser?.id;
        const selfTitle = 'No puede modificar su propio usuario';
        return (
          <div className="flex items-center gap-1">
            <Button
              variant="ghost"
              size="icon"
              className="size-8"
              aria-label={`Editar ${user.username}`}
              title={isSelf ? selfTitle : undefined}
              disabled={isSelf}
              aria-disabled={isSelf}
              onClick={() => setEditUser(user)}
            >
              <Pencil aria-hidden />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="size-8 text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300"
              aria-label={`Eliminar ${user.username}`}
              title={isSelf ? selfTitle : undefined}
              disabled={isSelf}
              aria-disabled={isSelf}
              onClick={() => setDeleteTarget(user)}
            >
              <Trash2 aria-hidden />
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Usuarios y roles"
        description="Gestión de cuentas de examinadores, supervisores y administradores"
        icon={<UsersRound className="size-5" aria-hidden />}
        actions={
          <Button onClick={() => setCreateOpen(true)} aria-label="Nuevo usuario">
            <UserPlus aria-hidden /> Nuevo usuario
          </Button>
        }
      />

      <div className="flex w-full flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="w-full max-w-sm">
          <Label htmlFor="user-search" className="sr-only">
            Buscar usuarios
          </Label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              id="user-search"
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Buscar por usuario, nombre o correo…"
              className="pl-9"
              aria-label="Buscar usuarios"
            />
          </div>
        </div>
      </div>

      <DataTable
        columns={columns}
        data={rows}
        isLoading={isLoading}
        error={isError ? normalizeError(error).message : null}
        onRetry={() => void refetch()}
        emptyTitle="Sin usuarios"
        emptyDescription="Ajuste la búsqueda o cree el primer usuario."
      />

      <UserFormDialog open={createOpen} onOpenChange={setCreateOpen} />

      <UserFormDialog
        open={editUser !== null}
        onOpenChange={(open) => {
          if (!open) setEditUser(null);
        }}
        user={editUser ?? undefined}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title={`¿Eliminar el usuario ${deleteTarget?.username ?? ''}?`}
        description="Esta acción queda registrada en auditoría y no se puede deshacer."
        confirmLabel="Eliminar"
        tone="danger"
        isPending={remove.isPending}
        onConfirm={() => {
          if (!deleteTarget) return;
          remove.mutate(deleteTarget.id, {
            onSettled: () => setDeleteTarget(null),
          });
        }}
      />
    </div>
  );
}
