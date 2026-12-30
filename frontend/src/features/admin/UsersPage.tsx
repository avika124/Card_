import { Ellipsis } from "lucide-react";
import { useState, type FormEvent } from "react";

import { TabIntro } from "@/app/SectionTabs";

import { PasswordInput } from "@/features/auth/PasswordInput";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Callout, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Field, Input, Select } from "@/components/ui/field";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { toast } from "@/components/ui/toast";
import type { Role, User } from "@/lib/api/types";
import { useUser } from "@/lib/auth";
import { formatDateTime, formatRelative, ROLE_LABEL } from "@/lib/format";

import { useAddUser, useResetPassword, useSetUserActive, useUnlinkSso, useUsers } from "./api";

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
  const unlink = useUnlinkSso();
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

  function unlinkFrom(user: User) {
    unlink.mutate(user.id, {
      onSuccess: () => toast.success(`${user.name} unlinked`, "Their next company sign-in links the account again."),
      onError: (error) => toast.error(`Could not unlink ${user.name}`, error.message),
    });
  }

  return (
    <>
      <TabIntro
        actions={
          <Button variant="primary" onClick={() => setAdding(true)}>
            Add a user
          </Button>
        }
      >
        Who can sign in to your organisation, and what they can do. Submitters send documents and see their own; reviewers
        in Compliance and Legal decide on every submission; administrators also manage people and settings.
      </TabIntro>
      <div className="border-t border-line">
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
                    <p className={user.is_active ? "truncate font-medium text-ink" : "truncate font-medium text-ink-3"}>
                      {user.name}
                      {user.id === me.id && <span className="ml-1.5 font-normal text-ink-3">(you)</span>}
                    </p>
                    <p className="truncate text-xs text-ink-3">
                      {user.email}
                      {user.sign_in === "sso" && " · company sign-in only"}
                      {user.sign_in === "both" && " · password or company sign-in"}
                    </p>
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
                      <span className="text-ink-3">Deactivated</span>
                    ) : user.must_change_password ? (
                      <span className="font-medium text-warning-700">Must set a password</span>
                    ) : (
                      "Active"
                    )}
                  </Td>
                  <Td className="align-middle">
                    <Menu>
                      <MenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${user.name}`}>
                          <Ellipsis />
                        </Button>
                      </MenuTrigger>
                      <MenuContent>
                        <MenuItem onSelect={() => setResetting(user)}>
                          Reset password
                        </MenuItem>
                        {(user.sign_in === "sso" || user.sign_in === "both") && (
                          <MenuItem onSelect={() => unlinkFrom(user)}>
                            Unlink company sign-in
                          </MenuItem>
                        )}
                        {user.is_active ? (
                          <MenuItem destructive disabled={user.id === me.id} onSelect={() => setDeactivating(user)}>
                            Deactivate
                          </MenuItem>
                        ) : (
                          <MenuItem onSelect={() => changeActive(user, true)}>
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
      </div>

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
    </>
  );
}
