import type { MetadataRoute } from "next";
import { absoluut } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/" },
    sitemap: absoluut("/sitemap.xml"),
  };
}
