import type { Metadata } from "next";
import { Pricing } from "@/components/landing/pricing";

export const metadata: Metadata = { title: "요금제 · de-tell" };

export default function PricingPage() {
  return (
    <main id="main" className="relative min-h-svh overflow-hidden">
      <div className="relative">
        <Pricing as="div" />
      </div>
    </main>
  );
}
