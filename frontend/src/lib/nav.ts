import { Accessibility, BarChart3, Bell, BookOpen, Brain, CalendarClock, CalendarDays, Car, ClipboardCheck, FileText, Gauge, GraduationCap,
  HeartPulse, IdCard, LayoutDashboard, Settings, ShieldCheck, Stethoscope, UserCog, UserRound, Users, Wallet, Wrench } from "lucide-react";
import type { Role } from "./api";

export type NavItem = { href: string; label: string; icon: any; roles?: Role[] };

export const CLIENT_NAV: NavItem[] = [
  { href: "/client", label: "Overview", icon: LayoutDashboard },
  { href: "/client/course", label: "Course Registration", icon: BookOpen },
  { href: "/client/progress", label: "Student Progress", icon: GraduationCap },
  { href: "/client/schedule", label: "My Schedule", icon: CalendarDays },
  { href: "/client/sick-leave", label: "Sick Leave", icon: Stethoscope },
  { href: "/client/accessibility", label: "Special Care & Accessibility", icon: Accessibility },
  { href: "/client/documents", label: "Documents & Licence", icon: IdCard },
  { href: "/client/notifications", label: "Notifications", icon: Bell },
  { href: "/client/profile", label: "My Profile", icon: UserRound },
];

export const INSTRUCTOR_NAV: NavItem[] = [
  { href: "/instructor", label: "Overview", icon: LayoutDashboard },
  { href: "/instructor/students", label: "My Students", icon: Users },
  { href: "/instructor/schedule", label: "My Schedule", icon: CalendarDays },
  { href: "/instructor/vehicle", label: "Vehicle Allocation", icon: Car },
  { href: "/instructor/vehicle-condition", label: "Vehicle Condition", icon: ClipboardCheck },
  { href: "/instructor/leave", label: "Leave Management", icon: HeartPulse },
  { href: "/instructor/assessment", label: "Student Assessment", icon: GraduationCap },
  { href: "/instructor/notifications", label: "Notifications", icon: Bell },
  { href: "/instructor/profile", label: "My Profile", icon: UserRound },
];

export const MANAGEMENT_NAV: NavItem[] = [
  { href: "/management", label: "Overview", icon: Gauge },
  { href: "/management/students", label: "Student Management", icon: Users },
  { href: "/management/instructors", label: "Instructor Management", icon: UserCog },
  { href: "/management/fleet", label: "Vehicle & Fleet", icon: Car },
  { href: "/management/scheduling", label: "Smart Scheduling", icon: CalendarClock },
  { href: "/management/leave", label: "Leave & Substitution", icon: HeartPulse },
  { href: "/management/courses", label: "Course Management", icon: BookOpen },
  { href: "/management/intelligence", label: "Driving Intelligence", icon: Brain },
  { href: "/management/accessibility", label: "Accessibility Management", icon: Accessibility },
  { href: "/management/documents", label: "Documents & Licences", icon: FileText },
  { href: "/management/finance", label: "Finance & Payments", icon: Wallet },
  { href: "/management/maintenance", label: "Maintenance", icon: Wrench },
  { href: "/management/reports", label: "Reports & Analytics", icon: BarChart3 },
  { href: "/management/notifications", label: "Notifications", icon: Bell },
  { href: "/management/settings", label: "Settings & Administration", icon: Settings },
];

export const AREA_LABEL = { CLIENT: "Learner portal", INSTRUCTOR: "Instructor workspace", MANAGEMENT: "Management" } as const;
export const SHIELD = ShieldCheck;
