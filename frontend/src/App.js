import React from 'react';
import { MotionConfig } from 'framer-motion';
import { AppProvider } from './context/AppContext';
import { WorkspacePage } from './pages/WorkspacePage';

function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProvider>
        <WorkspacePage />
      </AppProvider>
    </MotionConfig>
  );
}

export default App;
