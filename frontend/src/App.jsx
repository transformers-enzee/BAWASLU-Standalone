import { Toaster } from "@/components/ui/toaster"
import { QueryClientProvider } from '@tanstack/react-query'
import { queryClientInstance } from '@/lib/query-client'
import { BrowserRouter as Router, Route, Routes, useLocation, useParams } from 'react-router-dom';
import PageNotFound from './lib/PageNotFound';
import { AuthProvider, useAuth } from '@/lib/AuthContext';
import UserNotRegisteredError from '@/components/UserNotRegisteredError';
import ScrollToTop from './components/ScrollToTop';
import { Navigate } from 'react-router-dom';
import ProtectedRoute from '@/components/ProtectedRoute';
import Login from '@/pages/Login';
import Register from '@/pages/Register';
import ForgotPassword from '@/pages/ForgotPassword';
import ResetPassword from '@/pages/ResetPassword';
import Shell from '@/components/intel/Shell';
import StagingDemoFeedback from '@/pages/StagingDemoFeedback';
import StagingFeedbackWidget from '@/demo/StagingFeedbackWidget';
import AccessGate from '@/components/intel/AccessGate';
import Home from '@/pages/Home';
import SmartRadar from '@/pages/SmartRadar';
import SmartRadarLegacy from '@/pages/SmartRadarLegacy';
import SmartRadarQA from '@/pages/SmartRadarQA';
import AssessmentQAWorkbench from '@/pages/AssessmentQAWorkbench';
import Dev1ReferenceReview from '@/pages/Dev1ReferenceReview';
import Dev1PublicDocumentDemo from '@/pages/Dev1PublicDocumentDemo';
import AssessmentQADiagnostics from '@/pages/AssessmentQADiagnostics';
import AITestSetV1 from '@/pages/AITestSetV1';
import Watchlist from '@/pages/Watchlist';
import WatchlistPosts from '@/pages/WatchlistPosts';
import Inbox from '@/pages/Inbox';
import IntelligenceAssistant from '@/pages/IntelligenceAssistant';
import UnifiedAIAssistant from '@/pages/UnifiedAIAssistant';
import AI4Assistant from '@/pages/AI4Assistant';
import AI5Assistant from '@/pages/AI5Assistant';
import DANIAWorkspace from '@/pages/DANIAWorkspace';
import WorkspaceSectionStatus from '@/pages/WorkspaceSectionStatus';
import WorkspaceSamplePages from '@/pages/WorkspaceSamplePages';
import CaseManagement from '@/pages/CaseManagement';
import MonitoringOverview from '@/components/intel/MonitoringOverview';
import CandidateIntelligence from '@/pages/CandidateIntelligence';
import DANIAReviewer from '@/pages/DANIAReviewer';
import OfficerDecisionAssistant from '@/pages/OfficerDecisionAssistant';
import ManagementHome from '@/pages/ManagementHome';
// Keep legacy deep links and query parameters intact.
const ExistingRouteRedirect=({to})=>{
 const location=useLocation();
 return <Navigate to={{pathname:to,search:location.search,hash:location.hash}} replace/>;
};
// Legacy Human Review bookmarks must enter the officer-facing Gate 1 lane,
// not the standard Intelligence Inbox. Preserve campaign/result deep links.
const HumanReviewRouteRedirect=()=>{
 const location=useLocation();
 const query=new URLSearchParams(location.search);
 query.set('gate1','1');
 return <Navigate to={{pathname:'/inbox',search:'?'+query.toString(),hash:location.hash}} replace/>;
};
// Preserve old links while ensuring candidate pages use the same full-featured
// Watchlist view as the directory (including its tabs and monitoring controls).
const WatchlistProfileCanonicalRedirect=()=>{
 const location=useLocation(),{id}=useParams();
 const query=new URLSearchParams(location.search);
 query.set('person',String(id||''));
 return <Navigate to={{pathname:'/watchlist',search:'?'+query.toString(),hash:location.hash}} replace/>;
};
// Legacy /casework links are redirected into Intelligence Inbox.
const LegacyCaseworkRedirect=()=>{
 const location=useLocation();
 const qs=new URLSearchParams(location.search);
 qs.set('casework','1');
 return <Navigate to={'/inbox?'+qs.toString()} replace/>;
};
import AddIntelligence from '@/pages/AddIntelligence';
import IntelligenceDetail from '@/pages/IntelligenceDetail';
import DataSources from '@/pages/DataSources';
import SocialListening from '@/pages/SocialListening';
import CampaignPanel from '@/components/intel/CampaignPanel';

const CampaignDashboardPage=()=>{const {id}=useParams();if(window.__BAWASLU_DEMO_REPLICA__&&!['DEMO-CAMPAIGN-01','DEMO-CAMPAIGN-04'].includes(id))return <Navigate to="/social-listening" replace/>;return <CampaignPanel campaignId={id}/>};
import Validation from '@/pages/Validation';
import Administration from '@/pages/Administration';
import IntegrationReadiness from '@/pages/IntegrationReadiness';
import GovernanceReview from '@/pages/GovernanceReview';
import AcceptanceReview from '@/pages/AcceptanceReview';
import { LanguageProvider } from '@/lib/LanguageContext';
import UiLanguageLayer from '@/lib/UiLanguageLayer';

const demoLocation = Boolean(window.__BAWASLU_DEMO_REPLICA__);
const liveDemo = Boolean(window.__BAWASLU_LIVE_DEMO__);

const AuthenticatedApp = () => {
  const { isLoadingAuth, isLoadingPublicSettings, authError, appPublicSettings } = useAuth();
  const daniaEnabled = !demoLocation && appPublicSettings?.public_settings?.dania_enabled === true;
  const knowledgeEnabled = daniaEnabled && appPublicSettings?.public_settings?.dania_knowledge_enabled === true;

  // Show loading spinner while checking app public settings or auth
  if (isLoadingPublicSettings || isLoadingAuth) {
    return (
      <div className="fixed inset-0 flex items-center justify-center">
        <div className="w-8 h-8 border-4 border-slate-200 border-t-slate-800 rounded-full animate-spin"></div>
      </div>
    );
  }

  // Handle authentication errors
  if (authError) {
    if (authError.type === 'user_not_registered') {
      return <UserNotRegisteredError />;
    }
  }

  // Live demo reuses the actual staging pages, with a deliberately smaller
  // route surface and a separately authenticated read-only server principal.
  if(liveDemo)return <Routes>
    <Route element={<ProtectedRoute unauthenticatedElement={<div role="alert" className="p-6">Demo session expired. Reload to sign in again.</div>}/>}>
      <Route element={<Shell/>}>
        <Route element={<AccessGate permission="view_intelligence"/>}>
          <Route path="/" element={<Navigate to="/smart-radar" replace/>}/>
          <Route path="/smart-radar" element={<SmartRadar/>}/>
          <Route path="/monitoring" element={<MonitoringOverview/>}/>
          <Route path="/feedback" element={<StagingFeedbackWidget dedicated/>}/>
          <Route path="/workspace-status/electoral" element={<WorkspaceSamplePages section="electoral"/>}/>
          <Route path="/workspace-status/bawaslu" element={<WorkspaceSamplePages section="bawaslu"/>}/>
          <Route path="/workspace-status/candidate" element={<CandidateIntelligence/>}/>
          <Route path="/social-listening" element={<SocialListening/>}/>
          <Route path="/social-listening/campaigns/:id" element={<CampaignDashboardPage/>}/>
          <Route path="/watchlist" element={<Watchlist/>}/>
          <Route path="/watchlist/:id" element={<WatchlistProfileCanonicalRedirect/>}/>
          <Route path="/watchlist/:id/posts" element={<WatchlistPosts/>}/>
          <Route path="/inbox" element={<Inbox/>}/>
          <Route path="/human-review" element={<HumanReviewRouteRedirect/>}/>
          <Route path="/dania-ai" element={<ExistingRouteRedirect to="/smartr-ai"/>}/>
          <Route path="/smartr-ai" element={<WorkspaceSectionStatus section="dania"/>}/>
          <Route path="*" element={<Navigate to="/smart-radar" replace/>}/>
        </Route>
      </Route>
    </Route>
  </Routes>;

  // Render the main app
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {knowledgeEnabled && <Route path="/dania-reviewer" element={<DANIAReviewer />} />}
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<ProtectedRoute unauthenticatedElement={<Navigate to={`/login?returnTo=${encodeURIComponent(window.location.pathname + window.location.search + window.location.hash)}`} replace />} />}>
        <Route element={<Shell />}>
          <Route element={<AccessGate permission="view_intelligence" />}><Route path="/" element={<ExistingRouteRedirect to="/smart-radar" />} /></Route>
          <Route element={<AccessGate permission="view_intelligence" />}>
            <Route path="/command-center" element={<Home />} />
            <Route path="/command-centre" element={<ExistingRouteRedirect to="/smart-radar" />} />
            <Route path="/command-centre-old" element={<SmartRadarLegacy />} />
            <Route path="/smart-radar" element={<SmartRadar />} />
            <Route path="/smart-radar/qa" element={<SmartRadarQA />} />
          </Route>
          <Route element={<AccessGate permission="view_intelligence" />}>
            <Route path="/legacy-home" element={<Navigate to="/" replace />} />
            <Route path="/watchlist" element={<Watchlist />} />
            <Route path="/watchlist/:id" element={<WatchlistProfileCanonicalRedirect />} />
            <Route path="/watchlist/:id/posts" element={<WatchlistPosts />} />
            <Route path="/inbox" element={<Inbox />} />
            <Route path="/human-review" element={<HumanReviewRouteRedirect />} />
            <Route path="/intelligence/:id" element={<IntelligenceDetail />} />
          </Route>
          <Route element={<AccessGate permission="view_intelligence" />}>
            <Route path="/assistant" element={<IntelligenceAssistant workspace="OPERATIONS" />} />
            <Route path="/ai-assistant" element={<UnifiedAIAssistant workspace="OPERATIONAL" />} />
            <Route path="/ai-4" element={<AI4Assistant workspace="OPERATIONAL" />} />
            <Route path="/ai-5" element={<AI5Assistant workspace="OPERATIONAL" />} />
            {!demoLocation && <Route path="/dania-ai" element={<ExistingRouteRedirect to="/smartr-ai" />} />}
            {!demoLocation && <Route path="/smartr-ai" element={daniaEnabled?<DANIAWorkspace workspace="OPERATIONAL" knowledgeEnabled={knowledgeEnabled} showKnowledgeTab={false} />:<WorkspaceSectionStatus section="dania"/>} />}
            {!demoLocation && <Route path="/dania-knowledge" element={knowledgeEnabled?<Navigate to="/smartr-ai" replace />:<WorkspaceSectionStatus section="knowledge"/>} />}
            {!demoLocation && <Route path="/workspace-status/electoral" element={<WorkspaceSamplePages section="electoral"/>} />}
            {!demoLocation && <Route path="/workspace-status/bawaslu" element={<WorkspaceSamplePages section="bawaslu"/>} />}
            {!demoLocation && <Route path="/workspace-status/candidate" element={<CandidateIntelligence/>} />}
            {!demoLocation && <Route path="/case-management" element={<CaseManagement/>} />}
            {!demoLocation && <Route path="/monitoring" element={<MonitoringOverview/>} />}
            <Route path="/ai-assistant-v2-new" element={<OfficerDecisionAssistant workspace="OPERATIONS" />} />
             <Route path="/management" element={<ManagementHome />} />
             <Route path="/management/assistant" element={<IntelligenceAssistant workspace="MANAGEMENT" />} />
             <Route path="/management/ai-assistant" element={<UnifiedAIAssistant workspace="MANAGEMENT" />} />
             <Route path="/management/ai-4" element={<AI4Assistant workspace="MANAGEMENT" />} />
             <Route path="/management/ai-5" element={<AI5Assistant workspace="MANAGEMENT" />} />
              {daniaEnabled && <Route path="/management/dania-ai" element={<ExistingRouteRedirect to="/management/smartr-ai" />} />}
              {daniaEnabled && <Route path="/management/smartr-ai" element={<DANIAWorkspace workspace="MANAGEMENT" knowledgeEnabled={knowledgeEnabled} showKnowledgeTab={false} />} />}
             <Route path="/management/ai-assistant-v2-new" element={<OfficerDecisionAssistant workspace="MANAGEMENT" />} />
            <Route path="/casework" element={demoLocation?<Navigate to="/social-listening" replace/>:<LegacyCaseworkRedirect/>} />
          </Route>
          <Route element={<AccessGate permission="add_intelligence" />}><Route path="/add" element={<AddIntelligence />} /></Route>
          <Route element={<AccessGate permission="administration" />}>
            <Route path="/sources" element={<DataSources />} />
          </Route>
          <Route element={<AccessGate permission="view_intelligence" />}>
            <Route path="/social-listening" element={<SocialListening />} />
            <Route path="/social-listening/campaigns/:id" element={<CampaignDashboardPage />} />
          </Route>
          <Route element={<AccessGate permission="human_validation" />}>
            <Route path="/validation" element={<Validation />} />
          </Route>
          <Route element={<AccessGate permission="administration" />}>
            <Route path="/administration" element={<Administration />} />
            <Route path="/administration/demo-feedback" element={<StagingDemoFeedback />} />
            <Route path="/administration/users" element={<ExistingRouteRedirect to="/administration" />} />
            <Route path="/administration/integration" element={<IntegrationReadiness />} />
            <Route path="/administration/governance-review" element={<GovernanceReview />} />
            <Route path="/administration/assessment-qa" element={<AssessmentQAWorkbench />} />
            <Route path="/administration/assessment-qa/test-set" element={<AITestSetV1 />} />
            <Route path="/administration/reference-registry" element={<Dev1ReferenceReview />} />
            {!demoLocation && <Route path="/administration/quota" element={<WorkspaceSamplePages section="quota"/>} />}
            <Route path="/administration/public-document-evaluation" element={<Dev1PublicDocumentDemo />} />
            <Route path="/administration/assessment-qa/diagnostics" element={<AssessmentQADiagnostics />} />
            <Route path="/administration/acceptance-review" element={<AcceptanceReview />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<PageNotFound />} />
    </Routes>
  );
};


function App() {

  return (
    <LanguageProvider>
      <UiLanguageLayer />
      <AuthProvider>
      <QueryClientProvider client={queryClientInstance}>
        <Router basename={/^\/demo(?:\/|$)/.test(window.location.pathname)?'/demo':undefined}>
          <ScrollToTop />
          <AuthenticatedApp />
        </Router>
        <Toaster />
      </QueryClientProvider>
    </AuthProvider>
    </LanguageProvider>
  )
}

export default App