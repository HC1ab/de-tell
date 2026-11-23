import type { Metadata } from "next";
import { Pricing } from "@/components/landing/pricing";
import { Silk } from "@/components/landing/silk";

export const metadata: Metadata = { title: "요금제 · de-tell" };

export default function PricingPage() {
  return (
    <main id="main" className="relative min-h-svh overflow-hidden">
      <Silk className="opacity-60" />
      <div className="relative">
        <Pricing as="div" />
      </div>
    </main>
  );
}
