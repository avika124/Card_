import { Ellipsis, KeyRound, UserCheck, UserPlus, UserX } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PasswordInput } from "@/features/auth/PasswordInput";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Callout, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { Avatar, Page, PageHeader } from "@/components/ui/layout";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { Role, User } from "@/lib/api/types";
import { useUser } from "@/lib/auth";
import { formatDateTime, formatRelative, ROLE_LABEL } from "@/lib/format";

import { useAddUser, useResetPassword, useSetUserActive, useUsers } from "./api";

const MIN_LENGTH = 12;
const ROLE_HELP: Record<Role, string> = {
  submitter: "Submits documents and sees their own.",
  compliance: "Reviews and decides on every submission.",
  legal: "Reviews and decides on every submission.",
  admin: "Everything a reviewer can do, plus users and settings.",
};

function AddUserDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const add = useAddUser();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("submitter");
  const [department, setDepartment] = useState("");
  const [password, setPassword] = useState("");
  const [attempted, setAttempted] = useState(false);

  const problems = {
    name: name.trim() ? "" : "Enter the person's name.",
    email: /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ? "" : "Enter a valid email address.",
    password: password.length >= MIN_LENGTH ? "" : `Use at least ${MIN_LENGTH} characters.`,
  };

  function close() {
    onClose();
    setName("");
    setEmail("");
    setRole("submitter");
    setDepartment("");
    setPassword("");
    setAttempted(false);
    add.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problems.name || problems.email || problems.password) return;
    add.mutate(
      { name: name.trim(), email: email.trim(), role, department: department.trim(), password },
      {
        onSuccess: () => {
          toast.success("User added", `Give ${name.trim()} the temporary password yourself.`);
          close();
        },
      },
    );
  }

  const show = (problem: string) => (attempted && problem ? problem : undefined);

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && !add.isPending && close()}
      title="Add a user"
      footer={
        <>
          <Button onClick={close} disabled={add.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="add-user" variant="primary" loading={add.isPending}>
            Add user
          </Button>
        </>
      }
    >
      <form id="add-user" onSubmit={onSubmit} noValidate className="grid gap-5 sm:grid-cols-2">
        {add.isError && (
          <Callout tone="danger" className="sm:col-span-2">
            {add.error.message}
          </Callout>
        )}
        <Field label="Name" error={show(problems.name)}>
          <Input value={name} onChange={(event) => setName(event.target.value)} autoComplete="off" maxLength={200} />
        </Field>
        <Field label="Email" error={show(problems.email)}>
          <Input type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="off" />
        </Field>
        <Field label="Role" hint={ROLE_HELP[role]}>
          <Select value={role} onChange={(event) => setRole(event.target.value as Role)}>
            {(Object.keys(ROLE_LABEL) as Role[]).map((value) => (
              <option key={value} value={value}>
                {ROLE_LABEL[value]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Department" optional>
          <Input value={department} onChange={(event) => setDepartment(event.target.value)} maxLength={200} />
        </Field>
        <Field
          label="Temporary password"
          className="sm:col-span-2"
          error={show(problems.password)}
          hint={`At least ${MIN_LENGTH} characters. They will be asked to choose their own the first time they sign in.`}
        >
          <PasswordInput value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" />
        </Field>
      </form>
    </Dialog>
  );
}

function ResetPasswordDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const reset = useResetPassword();
  const [password, setPassword] = useState("");
  const [attempted, setAttempted] = useState(false);
  const problem = password.length >= MIN_LENGTH ? "" : `Use at least ${MIN_LENGTH} characters.`;

  function close() {
    onClose();
    setPassword("");
    setAttempted(false);
    reset.reset();
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (problem || !user) return;
    reset.mutate(
      { id: user.id, password },
      {
        onSuccess: () => {
          toast.success("Password reset", `${user.name} is signed out everywhere and must choose a new password.`);
          close();
        },
      },
    );
  }

  return (
    <Dialog
      open={user !== null}
      onOpenChange={(next) => !next && !reset.isPending && close()}
      title="Reset password"
      description={user ? `Set a temporary password for ${user.name} (${user.email}).` : undefined}
      size="sm"
      footer={
        <>
          <Button onClick={close} disabled={reset.isPending}>
            Cancel
          </Button>
          <Button type="submit" form="reset-password" variant="primary" loading={reset.isPending}>
            Reset password
          </Button>
        </>
      }
    >
      <form id="reset-password" onSubmit={onSubmit} noValidate className="space-y-4">
        {reset.isError && <Callout tone="danger">{reset.error.message}</Callout>}
        <Field
          label="Temporary password"
          error={attempted && problem ? problem : undefined}
          hint="This signs them out everywhere. They choose their own password the next time they sign in."
        >
          <PasswordInput value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" autoFocus />
        </Field>
      </form>
    </Dialog>
  );
}

export default function UsersPage() {
  const me = useUser();
  const users = useUsers();
  const setActive = useSetUserActive();
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState<User | null>(null);
  const [deactivating, setDeactivating] = useState<User | null>(null);

  function changeActive(user: User, active: boolean) {
    setActive.mutate(
      { id: user.id, active },
      {
        onSuccess: () => {
          toast.success(active ? `${user.name} can sign in again` : `${user.name} deactivated`);
          setDeactivating(null);
        },
        onError: (error) => toast.error(`Could not update ${user.name}`, error.message),
      },
    );
  }

  return (
    <Page>
      <PageHeader
        title="Users"
        description="Who can sign in to your organisation, and what they can do."
        actions={
          <Button variant="primary" onClick={() => setAdding(true)}>
            <UserPlus />
            Add a user
          </Button>
        }
      />
      <Card>
        {users.isPending ? (
          <SkeletonRows />
        ) : users.isError ? (
          <ErrorState what="the users" error={users.error} onRetry={() => users.refetch()} />
        ) : (
          <Table>
            <caption className="sr-only">Users in your organisation</caption>
            <THead>
              <tr>
                <Th>Person</Th>
                <Th>Role</Th>
                <Th className="hidden @4xl:table-cell">Department</Th>
                <Th className="hidden @3xl:table-cell">Last signed in</Th>
                <Th>Status</Th>
                <Th className="w-12">
                  <span className="sr-only">Actions</span>
                </Th>
              </tr>
            </THead>
            <tbody>
              {users.data.map((user) => (
                <Tr key={user.id}>
                  <Td>
                    <div className="flex items-center gap-3">
                      <Avatar name={user.name} className={user.is_active ? undefined : "bg-neutral-100 text-neutral-500"} />
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink">
                          {user.name}
                          {user.id === me.id && <span className="ml-1.5 font-normal text-ink-3">(you)</span>}
                        </p>
                        <p className="truncate text-13 text-ink-3">{user.email}</p>
                      </div>
                    </div>
                  </Td>
                  <Td className="whitespace-nowrap">{ROLE_LABEL[user.role] ?? user.role}</Td>
                  <Td className="hidden @4xl:table-cell">{user.department || <span className="text-ink-3">—</span>}</Td>
                  <Td className="hidden whitespace-nowrap @3xl:table-cell">
                    {user.last_login ? (
                      <time dateTime={user.last_login} title={formatDateTime(user.last_login)}>
                        {formatRelative(user.last_login)}
                      </time>
                    ) : (
                      <span className="text-ink-3">Never</span>
                    )}
                  </Td>
                  <Td>
                    {!user.is_active ? (
                      <Badge>Deactivated</Badge>
                    ) : user.must_change_password ? (
                      <Badge tone="warning">Must set a password</Badge>
                    ) : (
                      <Badge tone="success">Active</Badge>
                    )}
                  </Td>
                  <Td>
                    <Menu>
                      <MenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${user.name}`}>
                          <Ellipsis />
                        </Button>
                      </MenuTrigger>
                      <MenuContent>
                        <MenuItem icon={KeyRound} onSelect={() => setResetting(user)}>
                          Reset password
                        </MenuItem>
                        {user.is_active ? (
                          <MenuItem icon={UserX} destructive disabled={user.id === me.id} onSelect={() => setDeactivating(user)}>
                            Deactivate
                          </MenuItem>
                        ) : (
                          <MenuItem icon={UserCheck} onSelect={() => changeActive(user, true)}>
                            Reactivate
                          </MenuItem>
                        )}
                      </MenuContent>
                    </Menu>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <AddUserDialog open={adding} onClose={() => setAdding(false)} />
      <ResetPasswordDialog user={resetting} onClose={() => setResetting(null)} />
      <ConfirmDialog
        open={deactivating !== null}
        onOpenChange={(open) => !open && setDeactivating(null)}
        title={`Deactivate ${deactivating?.name ?? "this user"}?`}
        description="They will be signed out and unable to sign in. Their submissions and decisions are kept. You can reactivate them later."
        confirmLabel="Deactivate"
        destructive
        loading={setActive.isPending}
        onConfirm={() => deactivating && changeActive(deactivating, false)}
      />
    </Page>
  );
}
