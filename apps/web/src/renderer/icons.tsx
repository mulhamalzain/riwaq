import {
  CalendarBlank,
  CashRegister,
  Car,
  ChartBar,
  ClipboardText,
  Circle,
  Gift,
  ForkKnife,
  Storefront,
  CookingPot,
  House,
  Kanban,
  ListBullets,
  PencilRuler,
  Package,
  Receipt,
  Scissors,
  Stack,
  Ticket,
  Users,
  type Icon,
} from '@phosphor-icons/react';

/** Config icon keys -> Phosphor (Regular). Unknown keys fall back to a neutral dot. */
const ICONS: Record<string, Icon> = {
  calendar: CalendarBlank,
  cash: CashRegister,
  car: Car,
  chart: ChartBar,
  home: House,
  kanban: Kanban,
  list: ListBullets,
  designer: PencilRuler,
  package: Package,
  receipt: Receipt,
  scissors: Scissors,
  users: Users,
  tables: ForkKnife,
  kitchen: CookingPot,
  stock: Stack,
  recipes: ClipboardText,
  branches: Storefront,
  loyalty: Gift,
  gift: Ticket,
};

export function NavIcon({ name, className }: { name: string; className?: string }) {
  const Component = ICONS[name] ?? Circle;
  return <Component aria-hidden className={className} />;
}
