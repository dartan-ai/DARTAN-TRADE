"use client";

import { NewPlan, PlanCard } from "@/components/plans";
import { Page, Result } from "@/components/ui";
import { usePlans } from "@/lib/api";

export default function PlansPage() {
  const plans = usePlans();
  return (
    <Page title="Planes de inversión" intro="Reparte una cantidad ficticia entre empresas, fondos, oro o criptomonedas y mira cómo va. Va aparte de tu cuenta de práctica y de los bots.">
      <Result of={plans}>
        {(all) => (
          <div className="grid items-start gap-4 xl:grid-cols-2">
            {all.filter((p) => !p.closed_at).map((p) => <PlanCard key={p.id} plan={p} />)}
            <NewPlan onDone={() => window.scrollTo({ top: 0, behavior: "smooth" })} />
            {all.filter((p) => p.closed_at).map((p) => <PlanCard key={p.id} plan={p} />)}
          </div>
        )}
      </Result>
    </Page>
  );
}
