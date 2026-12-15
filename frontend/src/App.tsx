import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Matches from "./pages/Matches";
import MatchDetail from "./pages/MatchDetail";
import Live from "./pages/Live";
import Backtest from "./pages/Backtest";
import OddsLab from "./pages/OddsLab";
import Model from "./pages/Model";
import NotFound from "./pages/NotFound";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/matches" element={<Matches />} />
        <Route path="/matches/:matchId" element={<MatchDetail />} />
        <Route path="/live" element={<Live />} />
        <Route path="/backtest" element={<Backtest />} />
        <Route path="/lab" element={<OddsLab />} />
        <Route path="/model" element={<Model />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
