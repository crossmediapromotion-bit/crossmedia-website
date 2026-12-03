import "@/App.css";
import { createBrowserRouter, RouterProvider, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { recordNav } from "@/lib/navHistory";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { Toaster } from "sonner";
import PublicFooter from "@/components/layout/PublicFooter";
import { useEffect } from "react";
import { captureUTM, pingVisit } from "@/lib/tracking";
import { initRecaptcha } from "@/lib/recaptcha";
import PublicOverlays from "@/components/PublicOverlays";
import AuthCallback from "@/pages/public/AuthCallback";
import CompleteSignup from "@/pages/public/CompleteSignup";
import VerifyEmail from "@/pages/public/VerifyEmail";

import Home from "@/pages/public/Home";
import Services from "@/pages/public/Services";
import ServiceDetail from "@/pages/public/ServiceDetail";
import Pricing from "@/pages/public/Pricing";
import Calculator from "@/pages/public/Calculator";
import AdminEnquiries from "@/pages/admin/Enquiries";
import AdminHomeLeads from "@/pages/admin/HomeLeads";
import AdminServicePages from "@/pages/admin/ServicePages";
import AdminSiteSettings from "@/pages/admin/SiteSettings";
import AdminPageTitles from "@/pages/admin/PageTitles";
import RefundPolicy from "@/pages/public/RefundPolicy";
import AdminCalculatorSettings from "@/pages/admin/CalculatorSettings";
import About from "@/pages/public/About";
import Contact from "@/pages/public/Contact";
import GetStarted from "@/pages/public/GetStarted";
import Login from "@/pages/public/Login";
import { ForgotPassword, ResetPassword } from "@/pages/public/PasswordReset";
import Signup from "@/pages/public/Signup";
import PortfolioPublic from "@/pages/public/Portfolio";
import PortfolioProject from "@/pages/public/PortfolioProject";
import RequestCall from "@/pages/public/RequestCall";

import ArtistLayout from "@/pages/artist/ArtistLayout";
import ArtistHome from "@/pages/artist/ArtistHome";
import ArtistWallet from "@/pages/artist/Wallet";
import ArtistBillingDetails from "@/pages/artist/BillingDetails";
import AdminFinance from "@/pages/admin/Finance";
import AdminAuditLog from "@/pages/admin/AuditLog";
import ArtistServices from "@/pages/artist/Services";
import ArtistCart from "@/pages/artist/CampaignCart";
import ArtistCampaigns from "@/pages/artist/MyCampaigns";
import ArtistCampaignDetail from "@/pages/artist/CampaignDetail";
import ArtistFindTalent from "@/pages/artist/FindTalent";
import ArtistShowBookings from "@/pages/artist/ShowBookings";
import ArtistNotifs from "@/pages/artist/Notifications";
import PaymentSuccess from "@/pages/artist/PaymentSuccess";
import PaymentCancel from "@/pages/artist/PaymentCancel";

import CreatorLayout from "@/pages/creator/CreatorLayout";
import CreatorHome from "@/pages/creator/CreatorHome";
import CreatorEarnings from "@/pages/creator/Earnings";
import CreatorBonusActivity from "@/components/creator/BonusPanel";
import CreatorOpps from "@/pages/creator/Opportunities";
import CreatorBonusRules from "@/pages/creator/BonusRules";
import CreatorProfile from "@/pages/creator/Profile";
import CreatorDrafts from "@/pages/creator/CampaignDrafts";

import EnterpriseLayout from "@/pages/enterprise/EnterpriseLayout";
import EnterpriseHome from "@/pages/enterprise/EnterpriseHome";
import EnterpriseProposal from "@/pages/enterprise/RequestProposal";
import EnterpriseRequests from "@/pages/enterprise/Requests";

import AdminLayout from "@/pages/admin/AdminLayout";
import AdminApprovals, { MyApprovals } from "@/pages/admin/Approvals";
import AdminHome from "@/pages/admin/AdminHome";
import AdminCampaigns from "@/pages/admin/Campaigns";
import AdminCampaignDetail from "@/pages/admin/CampaignDetail";
import AdminCampaignDrafts from "@/pages/admin/CampaignDrafts";
import AdminInfluencers from "@/pages/admin/Influencers";
import AdminTalent from "@/pages/admin/Talent";
import AdminTalentEnquiries from "@/pages/admin/TalentEnquiries";
import AdminShowBookings from "@/pages/admin/ShowBookings";
import AdminCreatorVerification from "@/pages/admin/CreatorVerification";
import AdminUsers from "@/pages/admin/Users";
import AdminPricing from "@/pages/admin/Pricing";
import AdminPortfolio from "@/pages/admin/Portfolio";
import AdminHomepage from "@/pages/admin/Homepage";
import AdminWithdrawals from "@/pages/admin/Withdrawals";
import AdminRequests from "@/pages/admin/Requests";
import AdminFreeServices from "@/pages/admin/FreeServiceRequests";
import AdminSupportQueries from "@/pages/admin/SupportQueries";
import AdminPhoneReview from "@/pages/admin/PhoneReview";
import AdminCountries from "@/pages/admin/Countries";
import AdminReferrals from "@/pages/admin/Referrals";
import AdminCreatorBonuses from "@/pages/admin/CreatorBonuses";
import AdminCreatorNetwork from "@/pages/admin/CreatorNetwork";
import ClaimProfile from "@/pages/public/ClaimProfile";
import LegalPage from "@/pages/public/LegalPage";
import AdminLegal from "@/pages/admin/Legal";
import AdminTeam from "@/pages/admin/Team";
import AdminSecurity from "@/pages/admin/Security";
import NotificationSettings from "@/pages/shared/NotificationSettings";
import AdminNotificationTemplates from "@/pages/admin/NotificationTemplates";
import AdminRateReview from "@/pages/admin/RateReview";
import AdminPhotoMatching from "@/pages/admin/PhotoMatching";
import AdminCalculatorLeads from "@/pages/admin/CalculatorLeads";
import AdminCallRequests from "@/pages/admin/CallRequests";
import AdminBundleEditor from "@/pages/admin/BundleEditor";
import AdminRedrafts from "@/pages/admin/Redrafts";
import AcceptInvite from "@/pages/public/AcceptInvite";
import { CreatorReferralNotAvailable } from "@/components/creator/WelcomeBonus";
import ReferEarn from "@/pages/artist/ReferEarn";
import { captureRef } from "@/lib/referral";
import AdminDistribution from "@/pages/admin/Distribution";
import AdminDistributionReports from "@/pages/admin/DistributionReports";
import AdminTalentProfiles from "@/pages/admin/TalentProfiles";
import AdminExpertTalk from "@/pages/admin/ExpertTalk";
import ArtistServiceDetail from "@/pages/artist/ServiceDetail";
import ArtistInfluencerMarketing from "@/pages/artist/Influencers";
import AdminLegalConsults from "@/pages/admin/LegalConsultations";
import AdminPromoVerification from "@/pages/admin/PromoVerification";
import AdminCreatorMoney from "@/pages/admin/CreatorMoney";
import AdminCreatorProfiles from "@/pages/admin/CreatorProfiles";
import AdminBusinessEnquiries from "@/pages/admin/BusinessEnquiries";
import BusinessEnquiry from "@/pages/artist/BusinessEnquiry";
import BusinessInvoices from "@/pages/artist/BusinessInvoices";

import { NewsDetail } from "@/pages/artist/News";
import AdminNews from "@/pages/admin/News";
import AdminWhatsOn from "@/pages/admin/WhatsOn";
import AdminBrandCollabs from "@/pages/admin/BrandCollabs";
import AdminTalentTerms from "@/pages/admin/TalentTerms";
import AdminPaidServices from "@/pages/admin/PaidServices";
import { CreatorsHub, TalentHub, DistributionHub, EnquiriesHub, ServicesHub, PricingHub, FinanceHub } from "@/pages/admin/people/Hubs";
import CreatorForm from "@/pages/admin/people/CreatorForm";
import CreatorRecord from "@/pages/admin/people/CreatorRecord";
import PeopleAccounts from "@/pages/admin/people/Accounts";
import AccountRecord from "@/pages/admin/people/AccountRecord";
import { TalentRecord, Resolve as ResolvePerson } from "@/pages/admin/people/TalentRecord";
import PackageSelect from "@/pages/artist/paid/PackageSelect";
import OrderBrief from "@/pages/artist/paid/OrderBrief";
import Mgmt360Apply from "@/pages/artist/paid/Mgmt360Apply";

function Guard({ roles, children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-400">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.pending_completion && location.pathname !== "/complete-signup") return <Navigate to="/complete-signup" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to={user.role === "creator" && location.pathname.startsWith("/artist/refer") ? "/creator/refer" : "/"} replace />;
  return children;
}

function AuthOnly({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen flex items-center justify-center text-slate-400">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function Boot() {
  useEffect(() => { captureUTM(); captureRef(); initRecaptcha(); }, []);
  return null;
}

function RouteTracker() {
  const location = useLocation();
  useEffect(() => { recordNav(location); }, [location]);
  useEffect(() => {
    if (!location.pathname.startsWith("/admin")) pingVisit(location.pathname);
    if (!location.hash) window.scrollTo(0, 0);
  }, [location.pathname]);
  return null;
}

const DASHBOARD = /^\/(artist|creator|enterprise|admin)(\/|$)/;
function SiteFooter() {
  const { pathname } = useLocation();
  return DASHBOARD.test(pathname) ? null : <PublicFooter />;
}

function Shell() {
  return (
      <>
        <Boot />
        <RouteTracker />
        <PublicOverlays />
        <Toaster position="top-right" richColors />
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/services" element={<Services />} />
          <Route path="/services/:slug" element={<ServiceDetail />} />
          <Route path="/free-services" element={<Navigate to="/services#free-with-every-account" replace />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/calculator" element={<Calculator />} />
          <Route path="/about" element={<About />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/portfolio" element={<PortfolioPublic />} />
          <Route path="/portfolio/:slug" element={<PortfolioProject />} />
          <Route path="/get-started" element={<GetStarted />} />
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/signup/:role" element={<Signup />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/claim/:token" element={<ClaimProfile />} />
          <Route path="/auth/callback" element={<AuthCallback />} />
          <Route path="/complete-signup" element={<AuthOnly><CompleteSignup /></AuthOnly>} />
          <Route path="/request-call/:service" element={<RequestCall />} />
          <Route path="/privacy-policy" element={<Navigate to="/privacy" replace />} />
          <Route path="/privacy" element={<LegalPage slug="privacy" />} />
          <Route path="/terms" element={<LegalPage slug="terms" />} />
          <Route path="/refund-policy" element={<RefundPolicy />} />
          <Route path="/creator-terms" element={<LegalPage slug="creator-terms" />} />
          <Route path="/nda" element={<LegalPage slug="nda" />} />
          <Route path="/payment/success" element={<PaymentSuccess />} />
          <Route path="/payment/cancel" element={<PaymentCancel />} />

          <Route path="/artist" element={<Guard roles={["artist"]}><ArtistLayout /></Guard>}>
            <Route index element={<ArtistHome />} />
            <Route path="wallet" element={<ArtistWallet />} />
            <Route path="billing" element={<ArtistBillingDetails />} />
            <Route path="refer" element={<ReferEarn />} />
            <Route path="buy" element={<Navigate to="/artist/wallet?buy=1" replace />} />
            <Route path="buy-credits" element={<Navigate to="/artist/wallet?buy=1" replace />} />
            <Route path="services" element={<ArtistServices />} />
            <Route path="services/mgmt-360/apply" element={<Mgmt360Apply />} />
            <Route path="services/:slug/packages" element={<PackageSelect />} />
            <Route path="services/:slug/order/:orderId" element={<OrderBrief />} />
            <Route path="my-orders" element={<Navigate to="/artist/campaigns?tab=in_progress" replace />} />
            <Route path="services/:slug" element={<ArtistServiceDetail />} />
            <Route path="influencers" element={<Navigate to="/artist/services?section=influencers" replace />} />
            <Route path="pages" element={<Navigate to="/artist/services?section=pages" replace />} />
            <Route path="influencer-marketing" element={<ArtistInfluencerMarketing />} />
            <Route path="talk-to-us" element={<BusinessEnquiry />} />
            <Route path="custom-proposal" element={<BusinessEnquiry proposal />} />
            <Route path="invoices" element={<BusinessInvoices />} />
            <Route path="find-talent" element={<ArtistFindTalent />} />
            <Route path="talent-profile" element={<Navigate to="/artist/find-talent#my-profile" replace />} />
            <Route path="show-bookings" element={<ArtistShowBookings />} />
            <Route path="free-services" element={<Navigate to="/artist/services" replace />} />
            <Route path="free-services/distribution" element={<Navigate to="/artist/services/free-distribution" replace />} />
            <Route path="free-services/expert-talk" element={<Navigate to="/artist/services/expert-talk" replace />} />
            <Route path="free-services/media-pitching" element={<Navigate to="/artist/services/media-pitching" replace />} />
            <Route path="free-services/legal-resources" element={<Navigate to="/artist/services/legal-resources" replace />} />
            <Route path="brand-collabs/*" element={<Navigate to="/artist" replace />} />
            <Route path="news" element={<Navigate to="/artist" replace />} />
            <Route path="news/:nid" element={<NewsDetail />} />
            <Route path="cart" element={<ArtistCart />} />
            <Route path="campaigns" element={<ArtistCampaigns />} />
            <Route path="campaigns/:cid" element={<ArtistCampaignDetail />} />
            <Route path="drafts" element={<Navigate to="/artist/campaigns?tab=drafts" replace />} />
            <Route path="queries" element={<Navigate to="/artist" replace />} />
            <Route path="notifications" element={<ArtistNotifs />} />
            <Route path="notification-settings" element={<NotificationSettings />} />
          </Route>

          <Route path="/creator" element={<Guard roles={["creator"]}><CreatorLayout /></Guard>}>
            <Route index element={<CreatorHome />} />
            <Route path="opportunities" element={<CreatorOpps />} />
            <Route path="drafts" element={<CreatorDrafts />} />
            <Route path="earnings" element={<CreatorEarnings />} />
            <Route path="bonus-activity" element={<CreatorBonusActivity />} />
            <Route path="withdraw" element={<Navigate to="/creator/earnings" replace />} />
            <Route path="bonus-rules" element={<CreatorBonusRules />} />
            <Route path="profile" element={<CreatorProfile />} />
            <Route path="refer" element={<CreatorReferralNotAvailable />} />
            <Route path="notification-settings" element={<NotificationSettings />} />
          </Route>

          <Route path="/enterprise" element={<Guard roles={["enterprise"]}><EnterpriseLayout /></Guard>}>
            <Route index element={<EnterpriseHome />} />
            <Route path="proposal" element={<EnterpriseProposal />} />
            <Route path="requests" element={<EnterpriseRequests />} />
            <Route path="notification-settings" element={<NotificationSettings />} />
          </Route>

          <Route path="/admin/accept-invite" element={<AcceptInvite />} />
          <Route path="/admin" element={<Guard roles={["admin"]}><AdminLayout /></Guard>}>
            <Route index element={<AdminHome />} />
            <Route path="campaigns" element={<AdminCampaigns />} />
            <Route path="campaigns/:cid" element={<AdminCampaignDetail />} />
            <Route path="campaign-drafts" element={<AdminCampaignDrafts />} />
            <Route path="influencers" element={<AdminInfluencers />} />
            <Route path="rate-review" element={<AdminRateReview />} />
            <Route path="photo-matching" element={<AdminPhotoMatching />} />
            <Route path="bundles" element={<AdminBundleEditor />} />
            <Route path="talent" element={<TalentHub />} />
            <Route path="talent/record/:id" element={<TalentRecord />} />
            <Route path="creators" element={<CreatorsHub />} />
            <Route path="creators/new" element={<CreatorForm />} />
            <Route path="creators/card/:id/edit" element={<CreatorForm />} />
            <Route path="creators/record" element={<CreatorRecord />} />
            <Route path="artists" element={<PeopleAccounts key="artist" kind="artist" />} />
            <Route path="businesses" element={<PeopleAccounts key="business" kind="business" />} />
            <Route path="people/account/:id" element={<AccountRecord />} />
            <Route path="person/:id" element={<ResolvePerson />} />
            <Route path="talent-enquiries" element={<AdminTalentEnquiries />} />
            <Route path="talent-terms" element={<AdminTalentTerms />} />
            <Route path="show-bookings" element={<AdminShowBookings />} />
            <Route path="free-services" element={<AdminFreeServices />} />
            <Route path="queries" element={<AdminSupportQueries />} />
            <Route path="phone-review" element={<AdminPhoneReview />} />
            <Route path="countries" element={<AdminCountries />} />
            <Route path="referrals" element={<AdminReferrals />} />
            <Route path="creator-bonuses" element={<AdminCreatorBonuses />} />
            <Route path="creator-network" element={<AdminCreatorNetwork />} />
            <Route path="legal" element={<AdminLegal />} />
            <Route path="team" element={<AdminTeam />} />
            <Route path="approvals" element={<AdminApprovals />} />
            <Route path="approvals/mine" element={<MyApprovals />} />
            <Route path="security" element={<AdminSecurity />} />
            <Route path="notification-templates" element={<AdminNotificationTemplates />} />
            <Route path="notification-settings" element={<NotificationSettings />} />
            <Route path="redrafts" element={<AdminRedrafts />} />
            <Route path="finance" element={<FinanceHub />} />
            <Route path="audit-log" element={<AdminAuditLog />} />
            <Route path="distribution" element={<DistributionHub />} />
            <Route path="distribution-reports" element={<AdminDistributionReports />} />
            <Route path="talent-profiles" element={<AdminTalentProfiles />} />
            <Route path="expert-talk" element={<AdminExpertTalk />} />
            <Route path="brand-collabs" element={<AdminBrandCollabs />} />
            <Route path="news" element={<AdminNews />} />
            <Route path="whats-on" element={<AdminWhatsOn />} />
            <Route path="creator-verification" element={<AdminCreatorVerification />} />
            <Route path="users" element={<AdminUsers />} />
            <Route path="pricing" element={<PricingHub />} />
            <Route path="portfolio" element={<AdminPortfolio />} />
            <Route path="homepage" element={<AdminHomepage />} />
            <Route path="withdrawals" element={<AdminWithdrawals />} />
            <Route path="requests" element={<AdminRequests />} />
            <Route path="enquiries" element={<EnquiriesHub />} />
            <Route path="home-leads" element={<AdminHomeLeads />} />
            <Route path="service-pages" element={<AdminServicePages />} />
            <Route path="paid-services" element={<ServicesHub />} />
            <Route path="site-settings" element={<AdminSiteSettings />} />
            <Route path="page-titles" element={<AdminPageTitles />} />
            <Route path="calculator-settings" element={<AdminCalculatorSettings />} />
            <Route path="calculator-leads" element={<AdminCalculatorLeads />} />
            <Route path="call-requests" element={<AdminCallRequests />} />
            <Route path="legal-consults" element={<AdminLegalConsults />} />
            <Route path="promo-verification" element={<AdminPromoVerification />} />
            <Route path="advances" element={<AdminCreatorMoney />} />
            <Route path="creator-profiles" element={<AdminCreatorProfiles />} />
            <Route path="rate-requests" element={<AdminCreatorMoney initial="rates" />} />
            <Route path="business-enquiries" element={<AdminBusinessEnquiries />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <SiteFooter />
      </>
  );
}

const router = createBrowserRouter([{ path: "*", element: <Shell /> }]);

export default function App() {
  return (
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  );
}
