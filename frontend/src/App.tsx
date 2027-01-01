import { Route, Routes } from 'react-router-dom';
import { CharacterSheetPage } from './pages/CharacterSheetPage';
import { CharacterPrintPage } from './pages/CharacterPrintPage';
import { CreationWizardPage } from './pages/CreationWizardPage';
import { LevelUpWizardPage } from './pages/LevelUpWizardPage';
import { AdminPage } from './pages/AdminPage';
import { GmPage } from './pages/GmPage';

function App() {
  return (
    <Routes>
      <Route path="/" element={<CharacterSheetPage />} />
      <Route path="/occurrence/:occurrenceId" element={<CharacterSheetPage />} />
      <Route path="/print" element={<CharacterPrintPage />} />
      <Route path="/create" element={<CreationWizardPage />} />
      <Route path="/levelup/:characterId" element={<LevelUpWizardPage />} />
      <Route path="/admin" element={<AdminPage />} />
      <Route path="/sl" element={<GmPage />} />
    </Routes>
  );
}

export default App;
