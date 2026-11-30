import React, { Suspense, lazy } from 'react';
import { Routes, Route } from 'react-router-dom';
import Navbar from './components/Navbar';
import MobileNav from './components/MobileNav';
import Footer from './components/Footer';
import AiAssistantModal from './components/AiAssistantModal';
import ErrorBoundary from './components/ErrorBoundary';
import { Loader2 } from 'lucide-react';

// Code-split route components for optimal bundle performance
const LandingPage = lazy(() => import('./pages/LandingPage'));
const ReportPage = lazy(() => import('./pages/ReportPage'));
const TrackPage = lazy(() => import('./pages/TrackPage'));
const PublicBoardPage = lazy(() => import('./pages/PublicBoardPage'));
const StaffPortalPage = lazy(() => import('./pages/StaffPortalPage'));
const AdminDashboardPage = lazy(() => import('./pages/AdminDashboardPage'));
const AuthPage = lazy(() => import('./pages/AuthPage'));

function PageLoader() {
  return (
    <div className="flex-1 min-h-[60vh] flex flex-col items-center justify-center gap-3 text-slate-500">
      <Loader2 className="w-8 h-8 animate-spin text-emerald-600" />
      <span className="text-xs font-medium tracking-wide">Loading FixMyCampus...</span>
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <div className="flex flex-col min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors duration-200">
        {/* Skip to Content Accessibility Link */}
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:px-4 focus:py-2 focus:bg-emerald-600 focus:text-white focus:rounded-xl focus:shadow-lg focus:outline-none font-bold text-xs"
        >
          Skip to main content
        </a>

        <Navbar />

        <main id="main-content" className="flex-1 pb-16 md:pb-0" tabIndex={-1}>
          <Suspense fallback={<PageLoader />}>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/report" element={<ReportPage />} />
              <Route path="/track" element={<TrackPage />} />
              <Route path="/track/:complaintId" element={<TrackPage />} />
              <Route path="/board" element={<PublicBoardPage />} />
              <Route path="/staff" element={<StaffPortalPage />} />
              <Route path="/dashboard" element={<AdminDashboardPage />} />
              <Route path="/auth" element={<AuthPage />} />
              <Route path="*" element={<LandingPage />} />
            </Routes>
          </Suspense>
        </main>

        {/* Floating AI Campus Assistant */}
        <AiAssistantModal />

        <Footer />
        <MobileNav />
      </div>
    </ErrorBoundary>
  );
}
