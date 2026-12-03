import { AppShell } from '@/components/layout/AppShell';
import { SectionErrorBoundary } from '@/components/ui/ErrorBoundary';
import { ArchitectureGraphView } from '@/features/architecture/ArchitectureGraphView';
import { LibraryIngestView } from '@/features/library/LibraryIngestView';
import { RagWorkspaceView } from '@/features/workspace/RagWorkspaceView';
import { useWorkbenchStore } from '@/state/useWorkbenchStore';

export function App() {
  const activeRoute = useWorkbenchStore((s) => s.activeRoute);

  return (
    <AppShell>
      <SectionErrorBoundary sectionName={activeRoute}>
        {activeRoute === 'workspace' && <RagWorkspaceView />}
        {activeRoute === 'library' && <LibraryIngestView />}
        {activeRoute === 'architecture' && <ArchitectureGraphView />}
      </SectionErrorBoundary>
    </AppShell>
  );
}

export default App;

