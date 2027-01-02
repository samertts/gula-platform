import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Command, Search } from "lucide-react";
import { Button, Dialog, Input } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";
import { hasPermission, NAV_ITEMS } from "@/permissions";
import { hasReflectedPermission } from "@/permissions/liveCapabilities";

export function GlobalNavigationSearch() {
  const { t } = useTranslation();
  const { user, demoMode, effectivePermissions } = useAuth();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  const close = useCallback(() => {
    setOpen(false);
    setQuery("");
  }, []);

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "k") return;
      const target = event.target;
      if (target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
      event.preventDefault();
      setOpen(true);
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  const items = useMemo(() => {
    const role = user?.role ?? "citizen";
    const normalized = query.trim().toLocaleLowerCase();
    return Object.values(NAV_ITEMS)
      .flat()
      .filter((item) => !item.institutionalOnly || Boolean(user?.lab_id && role !== "citizen"))
      .filter((item) => {
        if (!item.permissions?.length) return true;
        if (demoMode) return item.permissions.some((permission) => hasPermission(role, permission));
        return hasReflectedPermission(effectivePermissions, item.permissions);
      })
      .map((item) => ({
        ...item,
        label: item.label.startsWith("nav.") ? t(item.label) : item.label,
      }))
      .filter((item, index, all) => all.findIndex((candidate) => candidate.path === item.path) === index)
      .filter((item) => !normalized || `${item.label} ${item.path}`.toLocaleLowerCase().includes(normalized))
      .slice(0, 12);
  }, [demoMode, effectivePermissions, query, t, user?.lab_id, user?.role]);

  return (
    <>
      <Button
        type="button"
        variant="outline"
        onClick={() => setOpen(true)}
        className="h-11 gap-2 rounded-xl border-slate-200 bg-slate-50 px-3 text-muted-foreground hover:border-primary/30 hover:bg-primary/5 dark:border-white/10 dark:bg-white/[0.04]"
        aria-label={t("common.search")}
      >
        <Search className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="hidden text-xs lg:inline">{t("common.search")}</span>
        <kbd className="hidden rounded-md border bg-white px-1.5 py-0.5 font-mono text-[10px] dark:bg-white/10 lg:inline">Ctrl K</kbd>
      </Button>
      <Dialog open={open} onClose={close} title={t("common.search")} className="max-w-xl">
        <div className="space-y-3">
          <div className="relative">
            <Search className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
            <Input
              autoFocus
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("common.search")}
              aria-label={t("common.search")}
              autoComplete="off"
              className="h-12 ps-10"
            />
          </div>
          <p className="text-xs text-muted-foreground" role="status" aria-live="polite">{t("common.total")}: {items.length}</p>
          {items.length > 0 ? (
            <nav aria-label={t("mobileNav.mainNavigation")} className="max-h-[55dvh] space-y-1 overflow-y-auto">
              {items.map((item) => (
                <Link
                  key={item.path}
                  to={item.path}
                  onClick={close}
                  className="flex min-h-12 items-center justify-between gap-3 rounded-xl border border-transparent px-3 py-2 text-sm transition-colors hover:border-teal-200 hover:bg-teal-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600 dark:hover:border-teal-900 dark:hover:bg-teal-950/30"
                >
                  <span className="min-w-0 truncate font-semibold">{item.label}</span>
                  <span className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
                    <span dir="ltr">{item.path}</span>
                    <Command className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                </Link>
              ))}
            </nav>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-300 px-4 py-8 text-center text-sm text-muted-foreground dark:border-white/15" role="status">
              {t("common.noData")}
            </div>
          )}
        </div>
      </Dialog>
    </>
  );
}
