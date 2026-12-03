import { TabbedSection } from "@/components/admin/TabbedSection";
import CreatorsList from "./Creators";
import AdminCreatorProfiles from "@/pages/admin/CreatorProfiles";
import AdminCreatorMoney from "@/pages/admin/CreatorMoney";
import AdminRateReview from "@/pages/admin/RateReview";
import AdminCreatorVerification from "@/pages/admin/CreatorVerification";
import AdminPhoneReview from "@/pages/admin/PhoneReview";
import AdminPhotoMatching from "@/pages/admin/PhotoMatching";
import AdminCreatorNetwork from "@/pages/admin/CreatorNetwork";
import AdminInfluencers from "@/pages/admin/Influencers";
import AdminTalent from "@/pages/admin/Talent";
import AdminTalentProfiles from "@/pages/admin/TalentProfiles";
import AdminTalentEnquiries from "@/pages/admin/TalentEnquiries";
import AdminTalentTerms from "@/pages/admin/TalentTerms";
import AdminDistribution from "@/pages/admin/Distribution";
import AdminDistributionReports from "@/pages/admin/DistributionReports";
import AdminEnquiries from "@/pages/admin/Enquiries";
import AdminBusinessEnquiries from "@/pages/admin/BusinessEnquiries";
import AdminRequests from "@/pages/admin/Requests";
import AdminPaidServices from "@/pages/admin/PaidServices";
import AdminFreeServices from "@/pages/admin/FreeServiceRequests";
import AdminPricing from "@/pages/admin/Pricing";
import AdminCreatorBonuses from "@/pages/admin/CreatorBonuses";
import AdminFinance from "@/pages/admin/Finance";
import AdminAuditLog from "@/pages/admin/AuditLog";

export const CreatorsHub = () => <TabbedSection testid="creators" tabs={[
  { key: "list", label: "All creators", el: <CreatorsList /> },
  { key: "changes", label: "Pending changes", el: <AdminCreatorProfiles /> },
  { key: "money", label: "Rates & advances", el: <AdminCreatorMoney /> },
  { key: "rates", label: "Rates to confirm", el: <AdminRateReview /> },
  { key: "verification", label: "Verification", el: <AdminCreatorVerification /> },
  { key: "phone", label: "Phone review", el: <AdminPhoneReview /> },
  { key: "photos", label: "Photo matching", el: <AdminPhotoMatching /> },
  { key: "invites", label: "Team-added & invites", el: <AdminCreatorNetwork /> },
  { key: "catalogue", label: "Import & stats", el: <AdminInfluencers /> },
]} />;

export const TalentHub = () => <TabbedSection testid="talent" tabs={[
  { key: "directory", label: "Talent", el: <AdminTalent /> },
  { key: "profiles", label: "Profiles to review", el: <AdminTalentProfiles /> },
  { key: "enquiries", label: "Talent enquiries", el: <AdminTalentEnquiries /> },
  { key: "terms", label: "Talent terms", el: <AdminTalentTerms /> },
]} />;

export const DistributionHub = () => <TabbedSection testid="distribution" tabs={[
  { key: "releases", label: "Releases", el: <AdminDistribution /> },
  { key: "reports", label: "Distribution reports", el: <AdminDistributionReports /> },
]} />;

export const EnquiriesHub = () => <TabbedSection testid="enquiries" tabs={[
  { key: "all", label: "Enquiries", el: <AdminEnquiries /> },
  { key: "business", label: "Business", el: <AdminBusinessEnquiries /> },
  { key: "proposals", label: "Calls & proposals", el: <AdminRequests /> },
]} />;

export const ServicesHub = () => <TabbedSection testid="services" tabs={[
  { key: "paid", label: "Paid services", el: <AdminPaidServices /> },
  { key: "free", label: "Free services", el: <AdminFreeServices /> },
]} />;

export const PricingHub = () => <TabbedSection testid="pricing" tabs={[
  { key: "engine", label: "Pricing engine", el: <AdminPricing /> },
  { key: "bonus", label: "Creator bonus & exchange rates", el: <AdminCreatorBonuses /> },
]} />;

export const FinanceHub = () => <TabbedSection testid="finance" tabs={[
  { key: "finance", label: "Finance", el: <AdminFinance /> },
  { key: "audit", label: "Audit log", el: <AdminAuditLog /> },
]} />;
