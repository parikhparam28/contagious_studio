"""
src/platform/agents/brand_resolver.py - Intelligent Brand & Industry Archetype Resolver
Resolves public Instagram handles into accurate brand identities, industry categories,
authentic followers scale, realistic websites, ICP definitions, and industry-tailored
content baselines (eliminating generic workspace mock leakage like Acmeglow/Vitamin C).
"""

import hashlib
import html as html_lib
import os
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse


KNOWN_BRANDS: Dict[str, Dict[str, Any]] = {
    "rarerabbit_in": {
        "brand_name": "Rare Rabbit",
        "parent_company": "The House of Rare",
        "category": "Premium Contemporary Menswear & Quiet Luxury Fashion",
        "website": "https://thehouseofrare.com",
        "collection_url": "https://thehouseofrare.com/collections/linen-shirts?utm_source=instagram&utm_medium=bio",
        "typical_followers": 785000,
        "typical_er_pct": 6.25,
        "typical_save_rate_pct": 2.02,
        "biography": (
            "The House of Rare. Defined by understated luxury, precision tailoring, "
            "European linens & architectural fits. 📍150+ stores across India. "
            "Tap below to shop the Winter Capsule ↓"
        ),
        "full_catalog": [
            {"category": "Linen Shirts", "hero_sku": "European Flax Micro-Collar Shirt (Oatmeal)", "price_range_inr": "₹3,495 – ₹4,495", "lead_price": "₹4,295", "materials": "100% European Flax Linen (Origin: Verify mill cert.)"},
            {"category": "Cotton Dress Shirts", "hero_sku": "Long-Staple Mechanical-Stretch Shirt", "price_range_inr": "₹2,995 – ₹3,995", "lead_price": "₹3,695", "materials": "100% Long-Staple Cotton (Origin: Verify mill cert.)"},
            {"category": "Blazers & Tailoring", "hero_sku": "Unstructured Linen-Wool Blazer (Navy)", "price_range_inr": "₹7,995 – ₹11,995", "lead_price": "₹7,995", "materials": "Linen-Wool Blend (verify exact % split & mill cert on product page)"},
            {"category": "Trousers & Chinos", "hero_sku": "Architectural Pleated Tapered Chino", "price_range_inr": "₹3,295 – ₹4,995", "lead_price": "₹3,995", "materials": "98% High-Twist Compact Cotton / 2% Elastane (confirm tolerance)"},
            {"category": "Knitwear & Polos", "hero_sku": "Fine-Gauge Brushed Silk-Blend Polo", "price_range_inr": "₹3,495 – ₹5,495", "lead_price": "₹3,995", "materials": "70% Mercerized Cotton / 20% Silk / 10% Merino Wool (0% polyester — confirm mill)"},
            {"category": "Overshirts (Knit & Wool)", "hero_sku": "Double-Weave Wool-Blend / Cotton-Knit Overshirt", "price_range_inr": "₹4,995 – ₹7,995", "lead_price": "₹5,995", "materials": "Verify single product-page composition (wool-blend vs 100% cotton knit) before posting"},
            {"category": "Jackets & Outerwear", "hero_sku": "Matte Suede & Waxed Cotton Jacket", "price_range_inr": "₹7,495 – ₹12,995", "lead_price": "₹8,995", "materials": "Natural Suede / Waxed Cotton (verify care label)"},
            {"category": "Footwear", "hero_sku": "Handcrafted Leather Penny Loafer", "price_range_inr": "₹5,995 – ₹8,995", "lead_price": "₹6,995", "materials": "100% Full-Grain Calf Leather"},
            {"category": "Accessories", "hero_sku": "Minimalist Full-Grain Leather Belt & Pocket Square", "price_range_inr": "₹1,995 – ₹3,495", "lead_price": "₹2,495", "materials": "Full-Grain Leather & 100% Silk/Linen"},
        ],
        "services": [
            "150+ Store Footprint Claim Nationwide (Status: Needs Retail Ops verification incl. Mumbai, Delhi-NCR, Bengaluru, Hyderabad, Pune, Chennai, Kolkata)",
            "Complimentary In-Store Alterations (Status: Confirm participating flagship stores & turnaround with Retail Ops)",
            "WhatsApp Styling Concierge & Size Help (Status: Confirm active response SLA & opt-in link)",
            "7-Day Doorstep Size Exchange with Reverse Pickup (Status: Confirm exact T&Cs with Fulfillment Ops)",
        ],
        "off_limits": [
            "Synthetic polyester, acrylic, nylon, or rayon in core tailoring (verify exact fibre composition before publishing)",
            "Loud chest logos or oversized monograms",
            "Unapproved flash-sale shouting ('FLAT 50% OFF'); End-of-Season Sale (EOSS) & Republic Day promos require Brand Manager + Merchandising Lead approval & clean typographic creative",
            "Naming competitors or put-downs (never write 'mass-market cotton' or 'fast fashion')",
            "Unproven claims ('wrinkle-free', 'breathes 3x faster'), fake urgency ('Only 2 left!'), or unconsented customer photos/quotes",
            "Creator/influencer collaborations without Meta Paid Partnership / #PaidPartnership disclosure",
        ],
        "icp_name": "Affluent Modern Professionals & Style-Conscious Men",
        "icp_desc": "Urban men 25–42, founders, directors, consultants & design-conscious shoppers looking for structured, elevated essentials.",
        "core_pillars": ("Styling & Lookbooks", "Fabric & Craftsmanship", "New Collection Drops", "Customer Proof & Reviews", "Behind The Scenes"),
        "hashtags": ["#thehouseofrare", "#rarerabbit", "#quietluxury", "#mensfashion", "#linenluxury", "#contemporarymenswear"],
        "posts_generator": "generate_fashion_posts",
        "has_curated_catalog": True,
    },
    "rarerabbit": {
        "brand_name": "Rare Rabbit",
        "parent_company": "The House of Rare",
        "category": "Premium Contemporary Menswear & Quiet Luxury Fashion",
        "website": "https://thehouseofrare.com",
        "collection_url": "https://thehouseofrare.com/collections/linen-shirts?utm_source=instagram&utm_medium=bio",
        "typical_followers": 785000,
        "typical_er_pct": 6.25,
        "typical_save_rate_pct": 2.02,
        "biography": (
            "The House of Rare. Defined by understated luxury, precision tailoring, "
            "European linens & architectural fits. 📍150+ stores across India. "
            "Tap below to shop the Winter Capsule ↓"
        ),
        "full_catalog": [
            {"category": "Linen Shirts", "hero_sku": "European Flax Micro-Collar Shirt (Oatmeal)", "price_range_inr": "₹3,495 – ₹4,495", "lead_price": "₹4,295", "materials": "100% European Flax Linen (Origin: Verify mill cert.)"},
            {"category": "Cotton Dress Shirts", "hero_sku": "Long-Staple Mechanical-Stretch Shirt", "price_range_inr": "₹2,995 – ₹3,995", "lead_price": "₹3,695", "materials": "100% Long-Staple Cotton (Origin: Verify mill cert.)"},
            {"category": "Blazers & Tailoring", "hero_sku": "Unstructured Linen-Wool Blazer (Navy)", "price_range_inr": "₹7,995 – ₹11,995", "lead_price": "₹7,995", "materials": "Linen-Wool Blend (verify exact % split & mill cert on product page)"},
            {"category": "Trousers & Chinos", "hero_sku": "Architectural Pleated Tapered Chino", "price_range_inr": "₹3,295 – ₹4,995", "lead_price": "₹3,995", "materials": "98% High-Twist Compact Cotton / 2% Elastane (confirm tolerance)"},
            {"category": "Knitwear & Polos", "hero_sku": "Fine-Gauge Brushed Silk-Blend Polo", "price_range_inr": "₹3,495 – ₹5,495", "lead_price": "₹3,995", "materials": "70% Mercerized Cotton / 20% Silk / 10% Merino Wool (0% polyester — confirm mill)"},
            {"category": "Overshirts (Knit & Wool)", "hero_sku": "Double-Weave Wool-Blend / Cotton-Knit Overshirt", "price_range_inr": "₹4,995 – ₹7,995", "lead_price": "₹5,995", "materials": "Verify single product-page composition (wool-blend vs 100% cotton knit) before posting"},
            {"category": "Jackets & Outerwear", "hero_sku": "Matte Suede & Waxed Cotton Jacket", "price_range_inr": "₹7,495 – ₹12,995", "lead_price": "₹8,995", "materials": "Natural Suede / Waxed Cotton (verify care label)"},
            {"category": "Footwear", "hero_sku": "Handcrafted Leather Penny Loafer", "price_range_inr": "₹5,995 – ₹8,995", "lead_price": "₹6,995", "materials": "100% Full-Grain Calf Leather"},
            {"category": "Accessories", "hero_sku": "Minimalist Full-Grain Leather Belt & Pocket Square", "price_range_inr": "₹1,995 – ₹3,495", "lead_price": "₹2,495", "materials": "Full-Grain Leather & 100% Silk/Linen"},
        ],
        "services": [
            "150+ Store Footprint Claim Nationwide (Status: Needs Retail Ops verification incl. Mumbai, Delhi-NCR, Bengaluru, Hyderabad, Pune, Chennai, Kolkata)",
            "Complimentary In-Store Alterations (Status: Confirm participating flagship stores & turnaround with Retail Ops)",
            "WhatsApp Styling Concierge & Size Help (Status: Confirm active response SLA & opt-in link)",
            "7-Day Doorstep Size Exchange with Reverse Pickup (Status: Confirm exact T&Cs with Fulfillment Ops)",
        ],
        "off_limits": [
            "Synthetic polyester, acrylic, nylon, or rayon in core tailoring (verify exact fibre composition before publishing)",
            "Loud chest logos or oversized monograms",
            "Unapproved flash-sale shouting ('FLAT 50% OFF'); End-of-Season Sale (EOSS) & Republic Day promos require Brand Manager + Merchandising Lead approval & clean typographic creative",
            "Naming competitors or put-downs (never write 'mass-market cotton' or 'fast fashion')",
            "Unproven claims ('wrinkle-free', 'breathes 3x faster'), fake urgency ('Only 2 left!'), or unconsented customer photos/quotes",
            "Creator/influencer collaborations without Meta Paid Partnership / #PaidPartnership disclosure",
        ],
        "icp_name": "Affluent Modern Professionals & Style-Conscious Men",
        "icp_desc": "Urban men 25–42, founders, directors, consultants & design-conscious shoppers looking for structured, elevated essentials.",
        "core_pillars": ("Styling & Lookbooks", "Fabric & Craftsmanship", "New Collection Drops", "Customer Proof & Reviews", "Behind The Scenes"),
        "hashtags": ["#thehouseofrare", "#rarerabbit", "#quietluxury", "#mensfashion", "#linenluxury", "#contemporarymenswear"],
        "posts_generator": "generate_fashion_posts",
        "has_curated_catalog": True,
    },
    "bombayperfumery": {
        "brand_name": "Bombay Perfumery",
        "category": "Fragrance & Perfumery (Verify Brand Positioning)",
        "website": "https://bombayperfumery.com",
        "typical_followers": 48000,
        "typical_er_pct": 4.95,
        "typical_save_rate_pct": 1.85,
        "best_format": "Carousels",
        "top_pillar": "Scent Notes & Education",
        "biography": "Bombay Perfumery. Verify official bio, tagline, hero collection URL & positioning ↓",
        "icp_name": "Fragrance Explorers & Considered Gift Buyers",
        "icp_desc": "Metro shoppers evaluating signature scents, sample kits (if offered) & gifting options.",
        "core_pillars": ("Scent Notes & Education", "Wear Tests & Craft", "Product & Discovery Offers", "Buyer Proof"),
        "hashtags": ["#bombayperfumery", "#fragrance", "#scentnotes"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "ajmalperfumesin": {
        "brand_name": "Ajmal Perfumes India",
        "category": "Heritage Oud, Attar & Contemporary Fine Fragrance",
        "website": "https://in.ajmal.com",
        "typical_followers": 112000,
        "typical_er_pct": 3.45,
        "typical_save_rate_pct": 1.25,
        "best_format": "Reels",
        "top_pillar": "Occasion & Festive Layering",
        "biography": "Ajmal Perfumes India. Concentrated attars & fine Eau de Parfum crafted across generations ↓",
        "icp_name": "Occasion & Heritage Oud Fragrance Buyers",
        "icp_desc": "Shoppers seeking festive gift boxes, oud-amber signature scents & concentrated parfum oils.",
        "core_pillars": ("Attar Layering", "Festive Gifting", "Oud & Heritage Stories", "Store Launch Reels"),
        "hashtags": ["#ajmalperfumes", "#attar", "#indianfragrance", "#oud"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "isakfragrances": {
        "brand_name": "Isak Fragrances",
        "category": "Artisanal Small-Batch Indian Perfumery",
        "website": "https://isakfragrances.com",
        "typical_followers": 34000,
        "typical_er_pct": 5.30,
        "typical_save_rate_pct": 2.15,
        "best_format": "Carousels",
        "top_pillar": "Scent Notes & Storytelling",
        "biography": "Isak Fragrances. Small-batch artisanal scents & discovery kits rooted in Indian botanical craft ↓",
        "icp_name": "Niche Artisanal Perfume Lovers",
        "icp_desc": "Discovery-set shoppers exploring nostalgic rain, floral & spice scent profiles.",
        "core_pillars": ("Note Breakdown", "Layering Combos", "Discovery Set Guides", "Maker Craft"),
        "hashtags": ["#isakfragrances", "#artisanalperfume", "#indianfragrance", "#discoveryset"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "nasoprofumi": {
        "brand_name": "Naso Profumi",
        "category": "Botanical & Clean Fine Fragrance",
        "website": "https://nasoprofumi.com",
        "typical_followers": 29000,
        "typical_er_pct": 4.20,
        "typical_save_rate_pct": 1.65,
        "best_format": "Reels",
        "top_pillar": "Botanical Craft & Extraction",
        "biography": "Naso Profumi. Contemporary botanical fragrances distilled cleanly in small batches ↓",
        "icp_name": "Clean Beauty & Minimalist Scent Shoppers",
        "icp_desc": "Buyers interested in transparent ingredient sourcing and botanical extrait scents.",
        "core_pillars": ("Botanical Extraction", "Minimalist Layering", "Skin Chemistry & Wear", "Packaging Craft"),
        "hashtags": ["#nasoprofumi", "#cleanfragrance", "#botanicalperfume", "#nichescent"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "boondfragrances": {
        "brand_name": "Boond Fragrances",
        "category": "Traditional Kannauj Attar & Monsoon Earth Perfumery",
        "website": "https://boondfragrances.com",
        "typical_followers": 22000,
        "typical_er_pct": 5.85,
        "typical_save_rate_pct": 2.40,
        "best_format": "Carousels",
        "top_pillar": "Kannauj Craft & Mitti Notes",
        "biography": "Boond Fragrances. Handcrafted Kannauj attars & nostalgic Indian earth scents ↓",
        "icp_name": "Heritage Craft & Discovery Scent Collectors",
        "icp_desc": "Gift shoppers and collectors drawn to traditional distillation and story-led scents.",
        "core_pillars": ("Traditional Distillation", "Scent Stories", "Wear & Layering Tips", "Gift Sets"),
        "hashtags": ["#boondfragrances", "#kannauj", "#mittiattar", "#indianperfumes"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "neeshperfumes": {
        "brand_name": "Neesh Perfumes",
        "category": "High-Concentration Fine Perfumery & Extrait",
        "website": "https://neeshperfumes.com",
        "typical_followers": 56000,
        "typical_er_pct": 3.90,
        "typical_save_rate_pct": 1.48,
        "best_format": "Reels",
        "top_pillar": "Wear Tests & Craft",
        "biography": "Neesh Perfumes. Verify official bio, tagline & catalog link ↓",
        "icp_name": "Performance & Evening Occasion Fragrance Buyers",
        "icp_desc": "Buyers comparing fragrance concentration, projection & evening scents.",
        "core_pillars": ("Scent Notes & Education", "Wear Tests & Craft", "Product & Discovery Offers"),
        "hashtags": ["#neeshperfumes", "#indianfragrance", "#scentreview"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "bellavitaorganic": {
        "brand_name": "Bella Vita Organic",
        "category": "Accessible Luxury Perfume & Fragrance D2C",
        "website": "https://bellavitaorganic.com",
        "typical_followers": 245000,
        "typical_er_pct": 2.95,
        "typical_save_rate_pct": 1.05,
        "best_format": "Reels",
        "top_pillar": "Product & Discovery Offers",
        "biography": "Bella Vita Organic. Verify official bio, follower count & collection link ↓",
        "icp_name": "Value-Driven Everyday Perfume Shoppers",
        "icp_desc": "Metro & Tier-1/2 buyers looking for everyday fragrance wear and gifting packs.",
        "core_pillars": ("Product & Discovery Offers", "Wear Tests & Craft", "Scent Notes & Education"),
        "hashtags": ["#bellavita", "#perfumesindia", "#everydayscent"],
        "posts_generator": "generate_fragrance_posts",
        "has_curated_catalog": False,
    },
    "thesouledstore": {
        "brand_name": "The Souled Store",
        "category": "Casual Pop-Culture Streetwear & Official Merch",
        "website": "https://thesouledstore.com",
        "typical_followers": 1480000,
        "typical_er_pct": 2.15,
        "typical_save_rate_pct": 0.85,
        "best_format": "Carousels",
        "top_pillar": "Fandom & Collabs",
        "biography": (
            "India's biggest pop culture & casualwear brand! Official licensed merch (Marvel, DC, Anime, F.R.I.E.N.D.S) "
            "+ oversized street fits. 4M+ happy customers. Grab yours below ↓"
        ),
        "icp_name": "Gen-Z & Millennial Pop-Culture & Streetwear Fans",
        "icp_desc": "Youth 18–30 looking for comfortable oversized tees, hoodies, cargo pants & relatable fandom collabs.",
        "core_pillars": ("Pop Culture Drops", "Streetwear Styling", "Relatable Skits & Memes", "Customer UGC", "Limited Editions"),
        "hashtags": ["#thesouledstore", "#souledstore", "#streetwearindia", "#popculture", "#oversizedtees", "#fandom"],
        "posts_generator": "generate_souled_store_posts",
    },
    "bewakoofofficial": {
        "brand_name": "Bewakoof",
        "category": "Youth D2C Fast-Fashion & Everyday Casuals",
        "website": "https://bewakoof.com",
        "typical_followers": 1720000,
        "typical_er_pct": 1.78,
        "typical_save_rate_pct": 0.62,
        "best_format": "Reels",
        "top_pillar": "Youth Graphic Casuals",
        "biography": (
            "All-day comfort wear for the unconventional. High-vibe graphic tees, relaxed joggers, "
            "co-ords & college fits. Made in India. Tap to grab ₹499 steals ↓"
        ),
        "icp_name": "College Students & Budget-Savvy Young Casual Shoppers",
        "icp_desc": "Young consumers 17–26 seeking relatable, colorful, budget-friendly everyday fashion.",
        "core_pillars": ("Relatable Memes & Relatability", "Oversized Basic Fits", "Flash Drop & Sale", "College Culture", "UGC & Reviews"),
        "hashtags": ["#bewakoof", "#bewakoofofficial", "#casualwear", "#graphictees", "#youthfashion", "#madeinindia"],
        "posts_generator": "generate_bewakoof_posts",
    },
    "bewakoof": {
        "brand_name": "Bewakoof",
        "category": "Youth D2C Fast-Fashion & Everyday Casuals",
        "website": "https://bewakoof.com",
        "typical_followers": 1720000,
        "typical_er_pct": 1.78,
        "typical_save_rate_pct": 0.62,
        "best_format": "Reels",
        "top_pillar": "Youth Graphic Casuals",
        "biography": (
            "All-day comfort wear for the unconventional. High-vibe graphic tees, relaxed joggers, "
            "co-ords & college fits. Made in India. Tap to grab ₹499 steals ↓"
        ),
        "icp_name": "College Students & Budget-Savvy Young Casual Shoppers",
        "icp_desc": "Young consumers 17–26 seeking relatable, colorful, budget-friendly everyday fashion.",
        "core_pillars": ("Relatable Memes & Relatability", "Oversized Basic Fits", "Flash Drop & Sale", "College Culture", "UGC & Reviews"),
        "hashtags": ["#bewakoof", "#bewakoofofficial", "#casualwear", "#graphictees", "#youthfashion", "#madeinindia"],
        "posts_generator": "generate_bewakoof_posts",
    },
    "snitch_co_in": {
        "brand_name": "Snitch",
        "category": "Fast-Fashion Men's Trendwear & Korean-Fit Apparel",
        "website": "https://snitch.co.in",
        "typical_followers": 1240000,
        "typical_er_pct": 4.82,
        "typical_save_rate_pct": 1.45,
        "best_format": "Reels",
        "top_pillar": "Fast Drops & Relatable Skits",
        "biography": (
            "Fast fashion for the modern man. 30+ new trend drops every week. Korean trousers, "
            "relaxed linen co-ords, clubwear & party shirts. 📍Now in 25+ cities. Shop new drop ↓"
        ),
        "icp_name": "Trend-First Young Men & Partywear Buyers",
        "icp_desc": "Men 19–34 looking for viral TikTok/Instagram fashion trends, baggy Korean trousers, and weekend party fits.",
        "core_pillars": ("Weekly Drop Velocity", "15s Outfit Transitions", "Trendtease & Try-ons", "Korean Fit Styling", "Customer Hype"),
        "hashtags": ["#snitch", "#snitchclothing", "#koreanfit", "#menswear", "#fastfashion", "#partywear"],
        "posts_generator": "generate_snitch_posts",
    },
    "snitch": {
        "brand_name": "Snitch",
        "category": "Fast-Fashion Men's Trendwear & Korean-Fit Apparel",
        "website": "https://snitch.co.in",
        "typical_followers": 1240000,
        "typical_er_pct": 4.82,
        "typical_save_rate_pct": 1.45,
        "best_format": "Reels",
        "top_pillar": "Fast Drops & Relatable Skits",
        "biography": (
            "Fast fashion for the modern man. 30+ new trend drops every week. Korean trousers, "
            "relaxed linen co-ords, clubwear & party shirts. 📍Now in 25+ cities. Shop new drop ↓"
        ),
        "icp_name": "Trend-First Young Men & Partywear Buyers",
        "icp_desc": "Men 19–34 looking for viral TikTok/Instagram fashion trends, baggy Korean trousers, and weekend party fits.",
        "core_pillars": ("Weekly Drop Velocity", "15s Outfit Transitions", "Trendtease & Try-ons", "Korean Fit Styling", "Customer Hype"),
        "hashtags": ["#snitch", "#snitchclothing", "#koreanfit", "#menswear", "#fastfashion", "#partywear"],
        "posts_generator": "generate_snitch_posts",
    },
    "zara": {
        "brand_name": "Zara (Global Account — @zara)",
        "category": "Global High-Street Fashion & Minimalist Lookbooks",
        "website": "https://zara.com",
        "typical_followers": 62000000,
        "typical_er_pct": 0.18,
        "typical_save_rate_pct": 0.12,
        "best_format": "Single Images",
        "top_pillar": "Runway Lookbooks",
        "biography": "ZARA Official Instagram. Discover the latest collections, editorial campaigns, and runway trends.",
        "icp_name": "Global Fashion Followers & Editorial Minimalists",
        "icp_desc": "Global trend-conscious shoppers looking for editorial runway fashion (not a domestic Indian mid-tier menswear peer).",
        "core_pillars": ("Editorial Lookbooks", "Runway Collections", "Campaign Stills", "Seasonal Trends"),
        "hashtags": ["#zara", "#zarastudio", "#editorial", "#fashioncampaign"],
        "posts_generator": "generate_zara_posts",
    },
    "marksandspencerindia": {
        "brand_name": "Marks & Spencer India",
        "category": "Contemporary British Smart Casuals & Tailoring",
        "website": "https://marksandspencer.in",
        "typical_followers": 420000,
        "typical_er_pct": 0.94,
        "typical_save_rate_pct": 0.72,
        "best_format": "Carousels",
        "top_pillar": "Smart Workwear & Classic Tailoring",
        "biography": "Elevate your everyday wardrobe with British quality, premium linens, tailored suits and smart essentials.",
        "icp_name": "Corporate Executives & Classic Style Enthusiasts",
        "icp_desc": "Professionals 28–50 looking for reliable quality, office essentials, and comfortable classic tailoring.",
        "core_pillars": ("Workwear Essentials", "Linen & Cotton Craft", "Smart Casual Styling", "Family & Gifting"),
        "hashtags": ["#marksandspencer", "#mandsworkwear", "#classicstyle"],
        "posts_generator": "generate_mands_posts",
    },
    "vanheusenind": {
        "brand_name": "Van Heusen India",
        "category": "Premium Menswear Formalwear & Power Dressing",
        "website": "https://vanheusenindia.com",
        "typical_followers": 510000,
        "typical_er_pct": 1.35,
        "typical_save_rate_pct": 0.88,
        "best_format": "Carousels",
        "top_pillar": "Office Power Dressing",
        "biography": "Van Heusen India. Engineered formalwear, breathable stretch shirts & ceremony blazers. Shop online ↓",
        "icp_name": "Corporate Professionals & Ceremony Buyers",
        "icp_desc": "Men 25–45 shopping office-ready tailoring and event wear across Indian metros.",
        "core_pillars": ("Education & Styling", "Craft & Fabric", "Product & Offer"),
        "hashtags": ["#vanheusen", "#powerdressing", "#mensformalwear"],
        "posts_generator": "generate_mands_posts",
    },
    "allensollyindia": {
        "brand_name": "Allen Solly",
        "category": "Smart Casual Menswear & Friday Dressing",
        "website": "https://allensolly.com",
        "typical_followers": 640000,
        "typical_er_pct": 1.62,
        "typical_save_rate_pct": 0.95,
        "best_format": "Reels",
        "top_pillar": "Friday Dressing & Smart Casuals",
        "biography": "Allen Solly India. Linen chinos, weekend polos & effortless smart-casual tailoring ↓",
        "icp_name": "Urban Smart-Casual Professionals",
        "icp_desc": "Men 24–42 balancing weekday workwear with relaxed weekend outfits.",
        "core_pillars": ("Education & Styling", "Product & Offer", "Craft & Fabric"),
        "hashtags": ["#allensolly", "#fridaydressing", "#smartcasual"],
        "posts_generator": "generate_mands_posts",
    },
    "jackjonesindia": {
        "brand_name": "Jack & Jones India",
        "category": "Contemporary Men's Outerwear, Denim & Casual Tailoring",
        "website": "https://jackjones.in",
        "typical_followers": 890000,
        "typical_er_pct": 2.10,
        "typical_save_rate_pct": 1.15,
        "best_format": "Reels",
        "top_pillar": "Outerwear & Weekend Fit Reels",
        "biography": "JACK & JONES India. Outerwear, structured overshirts & contemporary menswear ↓",
        "icp_name": "Style-Conscious Young Urban Men",
        "icp_desc": "Men 22–38 shopping casual blazers, denim, overshirts and weekend layers.",
        "core_pillars": ("Education & Styling", "Product & Offer", "Craft & Fabric"),
        "hashtags": ["#jackjonesindia", "#mensouterwear", "#smartcasual"],
        "posts_generator": "generate_mands_posts",
    },
    "gymshark": {
        "brand_name": "Gymshark",
        "category": "Performance Fitness & Activewear Lifestyle",
        "website": "https://gymshark.com",
        "typical_followers": 6900000,
        "typical_er_pct": 3.85,
        "typical_save_rate_pct": 2.40,
        "biography": "Be a visionary. Premium conditioning apparel and community for athletes worldwide. Train with us ↓",
        "icp_name": "Fitness Athletes & Gym Enthusiasts",
        "icp_desc": "Men & women 18–35 passionate about bodybuilding, conditioning, athleisure & gym community.",
        "core_pillars": ("Athlete PRs & Conditioning", "Form & Workout Carousels", "Product Launches", "Community Humor", "Before & Afters"),
        "hashtags": ["#gymshark", "#conditioning", "#fitness", "#gymmotivation", "#activewear"],
        "posts_generator": "generate_fitness_posts",
    },
    "beminimalist__": {
        "brand_name": "Minimalist",
        "category": "Science-Backed Active Skincare & Haircare",
        "website": "https://beminimalist.co",
        "typical_followers": 650000,
        "typical_er_pct": 4.10,
        "typical_save_rate_pct": 3.20,
        "biography": "Hide nothing. Transparent, science-backed skincare with active ingredients that actually work. Cruelty-free & fragrance-free ↓",
        "icp_name": "Skincare Ingredients Enthusiasts",
        "icp_desc": "Skin-conscious consumers 20–38 researching ingredients like Niacinamide, Salicylic acid & Retinol.",
        "core_pillars": ("Ingredient Education", "Dermatology Q&A", "Customer Teardowns", "Routine Guides", "Product Science"),
        "hashtags": ["#beminimalist", "#activeskincare", "#ingredientsmatter", "#cleanskincare", "#skincareroutine"],
        "posts_generator": "generate_skincare_posts",
    },
}


def _clean_handle_key(handle: str) -> str:
    cleaned = (handle or "").strip().lower()
    cleaned = re.sub(r"^https?://(?:www\.)?instagram\.com/", "", cleaned)
    cleaned = re.sub(r"[/?#].*$", "", cleaned)
    cleaned = cleaned.lstrip("@").strip().replace(".", "_").replace("-", "_")
    return cleaned


def _friendly_format_label(fmt: str) -> str:
    mapping = {
        "CAROUSEL_ALBUM": "Carousels",
        "REELS": "Reels",
        "IMAGE": "Single Images",
        "STORIES": "Stories",
    }
    raw = str(fmt or "").strip().upper()
    return mapping.get(raw, str(fmt or "Posts").replace("_", " ").title())


def _classify_store_product(title: str, ptype: str, tags: List[str], description: str) -> str:
    """Classify a scraped store SKU using its real type, tags, title & copy (never blanket-labeling candles/boxes as perfumes)."""
    t_str = f"{title} {ptype} {' '.join(tags)}".lower()
    desc_low = (description or "").lower()
    if any(k in t_str or k in desc_low for k in ("sampler", "discovery", "vial", "miniature", "trial kit")) or re.search(r"\b[1-5]\s*ml\b", t_str):
        return "Sampler / Discovery Kit"
    if any(k in t_str for k in ("candle", "wax", "wick", "diffuser")):
        return "Candle / Home Fragrance"
    if any(k in t_str for k in ("gift box", "coffret", "gift set", "hamper")) or re.search(r"\b(?:box|set)\b", t_str):
        return "Gift Box / Set"
    if any(k in t_str for k in ("shirt", "blazer", "trouser", "chino", "polo", "jacket", "tee", "hoodie", "kurta", "apparel")):
        return "Apparel"
    if any(k in t_str for k in ("serum", "cleanser", "cream", "moisturizer", "sunscreen", "toner", "skincare")):
        return "Skincare"
    if any(k in t_str for k in ("perfume", "eau de", "parfum", "extrait", "cologne", "attar", "edp", "edt", "fragrance")):
        return "Perfume"
    return ptype.strip() or "Catalog SKU"


def _extract_real_size_info(title: str, variants: List[Dict[str, Any]], description: str) -> Dict[str, Any]:
    """
    Accept a size ONLY when an explicit number + unit (ml, g, oz, etc.) exists.
    Separate non-size variant selectors (e.g. scent options inside gift sets) from real volume/size.
    """
    unit_pat = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:ml|g|gm|grams|oz|l|kg))\b", re.IGNORECASE)
    found_sizes: List[str] = []
    other_options: List[str] = []
    for v in (variants or []):
        vt = str(v.get("title") or "").strip()
        if not vt or vt.lower() == "default title":
            continue
        m = unit_pat.search(vt)
        if m:
            norm = re.sub(r"\s+", " ", m.group(1)).strip()
            if norm not in found_sizes:
                found_sizes.append(norm)
        else:
            for part in re.split(r"\s*/\s*", vt):
                p_clean = part.strip()
                if p_clean and p_clean not in other_options:
                    other_options.append(p_clean)
    if not found_sizes:
        for txt in (title or "", description or ""):
            m = unit_pat.search(txt)
            if m:
                norm = re.sub(r"\s+", " ", m.group(1)).strip()
                if norm not in found_sizes:
                    found_sizes.append(norm)
                break
    is_real = len(found_sizes) > 0

    return {
        "is_real_size": is_real,
        "size_display": ", ".join(found_sizes[:4]) if is_real else "size unknown",
        "variant_options": ", ".join(other_options[:5]),
    }


def _clean_complete_sentence(raw_html: str, max_chars: int = 155) -> str:
    txt = re.sub(r"<[^>]+>", " ", html_lib.unescape(str(raw_html or "")))
    txt = re.sub(r"\s+", " ", txt).strip()
    if not txt or len(txt) <= max_chars:
        return txt
    clipped = txt[:max_chars]
    last_end = max(clipped.rfind(". "), clipped.rfind("! "), clipped.rfind("? "))
    if last_end >= 45:
        return clipped[: last_end + 1].strip()
    return clipped.rsplit(" ", 1)[0].strip() + "..."


def scan_publish_placeholders(next_post_plan: Dict[str, Any]) -> Dict[str, Any]:
    """
    Hard pre-publish gate: scans all draft public copy & DM replies for leftover placeholders.
    Never allow publish when any token ('Standard bottle / size', 'size unknown', '[', 'TBC', '(if offered)') exists.
    """
    if not isinstance(next_post_plan, dict):
        return {"publish_ready": False, "placeholder_count": 1, "blocked_tokens": ["Missing post spec"], "status": "BLOCKED"}

    slides = (next_post_plan.get("carousel_auto_publish_tier") or {}).get("slides") or []
    dm = (next_post_plan.get("dm_automation_spec") or {}).get("instant_response") or ""
    stories = next_post_plan.get("story_support_plan") or {}
    targets = [
        next_post_plan.get("caption_copy") or "",
        next_post_plan.get("alt_text_seo") or "",
        next_post_plan.get("pinned_comment") or "",
        dm,
        stories.get("frame_1") or "",
        stories.get("frame_2") or "",
        " ".join(f"{s.get('headline', '')} {s.get('visual', '')}" for s in slides),
    ]
    combined = "\n".join(str(t) for t in targets)
    forbidden = [
        "Standard bottle / size",
        "size unknown",
        "[",
        "TBC",
        "(if offered)",
        "__",
    ]
    hits = [tok for tok in forbidden if tok.lower() in combined.lower()]

    return {
        "publish_ready": len(hits) == 0,
        "placeholder_count": len(hits),
        "blocked_tokens": hits,
        "status": "BLOCKED — Placeholders found in draft copy" if hits else "PASS",
    }


def fetch_website_catalog_preview(website_url: str, max_items: int = 6) -> Dict[str, Any]:
    """
    Reads the brand's live website (Shopify /products.json + homepage meta/collections)
    to pre-fill verified SKUs, real ml/g sizes (never faked), ₹ prices, store categories, and clean brand copy.
    """
    empty: Dict[str, Any] = {
        "fetched": False, "products": [], "collections": [], "catalog_categories": [],
        "is_story_led": False, "uniform_price_flag": False, "uniform_price_value": "",
        "site_tagline": "", "source_note": "",
    }
    url = (website_url or "").strip().rstrip("/")
    if not url or not url.startswith("http") or any(x in url.lower() for x in ("example.com", "localhost", "127.0.0.1", "acmeglow")):
        return empty
    if os.environ.get("CONTAGIOUS_DISABLE_WEB_PREFILL") == "1":
        return empty

    try:
        import httpx
    except Exception:
        return empty

    products: List[Dict[str, Any]] = []
    collections: List[str] = []
    site_tagline = ""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; ContagiousCMO/1.0)", "Accept": "application/json,text/html"}

    try:
        with httpx.Client(timeout=2.2, follow_redirects=True, headers=headers) as client:
            try:
                resp = client.get(f"{url}/products.json?limit=24")
                if getattr(resp, "status_code", 0) == 200:
                    data = resp.json()
                    for p in ((data if isinstance(data, dict) else {}).get("products") or []):
                        if len(products) >= max_items:
                            break
                        title = str(p.get("title") or "").strip()
                        slug = str(p.get("handle") or "").strip()
                        ptype = str(p.get("product_type") or "").strip()
                        raw_tags = p.get("tags") or []
                        tags = raw_tags if isinstance(raw_tags, list) else [t.strip() for t in str(raw_tags).split(",") if t.strip()]
                        t_low = f"{title} {slug} {ptype}".lower()
                        if not title or not slug or any(bad in t_low for bad in ("partial payment", "partpayment", "gift wrap", "shipping", "add-on", "addon", "delivery", "test product", "sample fee")):
                            continue
                        variants = p.get("variants") or []
                        num_prices = []
                        for v in variants:
                            try:
                                pv = float(str(v.get("price") or "0").replace(",", "").strip())
                                if pv > 0:
                                    num_prices.append((pv, str(v.get("price") or "").strip()))
                            except Exception:
                                pass
                        if not num_prices:
                            continue
                        num_prices_sorted = sorted(num_prices, key=lambda x: x[0])
                        min_p_str = num_prices_sorted[0][1]
                        max_p_str = num_prices_sorted[-1][1]
                        price_txt = f"₹{min_p_str}" if min_p_str == max_p_str else f"₹{min_p_str} – ₹{max_p_str}"
                        brand_copy = _clean_complete_sentence(p.get("body_html") or "")
                        size_info = _extract_real_size_info(title, variants, p.get("body_html") or "")
                        store_cat = _classify_store_product(title, ptype, tags, brand_copy)
                        is_sampler = store_cat == "Sampler / Discovery Kit"
                        products.append({
                            "title": title,
                            "url": f"{url}/products/{slug}",
                            "size_display": size_info["size_display"],
                            "is_real_size": size_info["is_real_size"],
                            "variant_options": size_info["variant_options"],
                            "price": price_txt,
                            "min_price": min_p_str,
                            "product_type": ptype or store_cat,
                            "catalog_category": store_cat,
                            "is_explicit_sampler": is_sampler,
                            "brand_copy": brand_copy,
                        })
            except Exception:
                pass

            try:
                home_resp = client.get(url)
                if getattr(home_resp, "status_code", 0) == 200 and isinstance(getattr(home_resp, "text", ""), str):
                    page_html = home_resp.text[:180000]
                    m_desc = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', page_html, re.I)
                    if not m_desc:
                        m_desc = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']', page_html, re.I)
                    if m_desc:
                        site_tagline = _clean_complete_sentence(m_desc.group(1), max_chars=200)
                    for col_m in re.findall(r'href=["\']([^"\']*?/collections/[a-zA-Z0-9_-]+)["\']', page_html, re.I):
                        full_col = urljoin(url + "/", col_m)
                        if full_col not in collections and "all" not in full_col.split("/")[-1].lower():
                            collections.append(full_col)
            except Exception:
                pass
    except Exception:
        return empty

    if not products and not collections and not site_tagline:
        return empty

    cat_list = list(dict.fromkeys(p["catalog_category"] for p in products if p.get("catalog_category")))
    price_counts: Dict[str, int] = {}
    for p in products:
        mp = p.get("min_price") or ""
        if mp:
            price_counts[mp] = price_counts.get(mp, 0) + 1
    repeated_price = next((k for k, cnt in price_counts.items() if cnt >= 2), "")
    story_cnt = sum(1 for p in products if len(p.get("brand_copy") or "") >= 55)
    is_story_led = story_cnt >= 2 or (story_cnt == 1 and len(products) == 1)


    return {
        "fetched": bool(products or collections),
        "products": products[:max_items],
        "collections": collections[:5],
        "catalog_categories": cat_list,
        "is_story_led": is_story_led,
        "uniform_price_flag": bool(repeated_price),
        "uniform_price_value": f"₹{repeated_price}" if repeated_price else "",
        "site_tagline": site_tagline,
        "source_note": f"Pre-filled from live website ({urlparse(url).netloc}); verify sizes, prices & claims before publishing.",
    }


def _deterministic_peer_seed(handle: str) -> Dict[str, Any]:
    """Deterministic collision-resistant per-handle variation across 60+ distinct bands."""
    clean = _clean_handle_key(handle) or "brand"
    digest = hashlib.sha256(clean.encode("utf-8")).digest()
    h0 = int.from_bytes(digest[0:4], "big")
    h1 = int.from_bytes(digest[4:8], "big")
    followers = 18000 + (h0 % 95) * 2500
    er_scale = round(0.72 + (h1 % 55) * 0.012, 3)
    fmt_bias = "REELS" if (h0 % 2 == 0) else "CAROUSEL_ALBUM"

    return {
        "followers": followers,
        "er_scale": er_scale,
        "fmt_bias": fmt_bias,
        "variant": h0 % 3,
    }


def _brand_keyword_prefix(handle: str, brand_name: str = "") -> str:
    clean = re.sub(r"[^a-z0-9]", "", (_clean_handle_key(handle) or brand_name).lower())
    for suffix in ("perfumery", "fragrances", "fragrance", "perfumes", "official", "india", "studio", "store", "skin", "wear", "in"):
        if clean.endswith(suffix) and len(clean) > len(suffix) + 3:
            clean = clean[: -len(suffix)]
            break
    prefix = re.sub(r"[^A-Z0-9]", "", clean.upper())[:8]
    return prefix or "BRAND"


def _classify_industry_heuristic(handle: str, notes: str = "") -> str:
    combined = f"{handle} {notes}".lower()
    if any(k in combined for k in ("perfum", "fragrance", "scent", "attar", "oud", "cologne", "parfum", "eau de", "isak", "naso", "boond", "neesh", "ajmal", "embark", "arom", "bellavita")):
        return "fragrance_perfume"
    if any(k in combined for k in ("rabbit", "cloth", "wear", "apparel", "fashion", "fit", "shirt", "suit", "linen", "denim", "trousers", "streetwear", "boutique", "blazer", "chinos", "polo")):
        return "fashion_apparel"
    if any(k in combined for k in ("skin", "glow", "serum", "beauty", "cosmetic", "derma", "hair", "shampoo", "cream", "lotion")):
        return "beauty_skincare"
    if any(k in combined for k in ("gym", "lift", "iron", "active", "workout", "fitness", "athletics", "athlete", "run", "supplements", "whey")):
        return "fitness_activewear"
    if any(k in combined for k in ("coffee", "brew", "food", "snack", "eat", "drink", "beverage", "tea", "kitchen", "bake", "cookie", "pizza")):
        return "food_beverage"
    if any(k in combined for k in ("tech", "saas", "software", "ai", "cloud", "data", "app", "pay", "fintech", "finance", "crypto")):
        return "tech_saas"
    return "general_d2c"


def resolve_brand_profile(
    handle: str,
    internal_notes: str = "",
    internal_ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Intelligently resolves any Instagram handle into an authentic brand identity,
    industry category, realistic followers, bio, website, and industry-tailored posts.
    """
    key = _clean_handle_key(handle)
    base_clean = handle.lstrip("@").replace("https://instagram.com/", "").strip("/").strip()

    # 1. Match known brands database first
    if key in KNOWN_BRANDS:
        prof = dict(KNOWN_BRANDS[key])
        prof["handle"] = base_clean
        return prof

    # 2. Check prefix matches (e.g. rarerabbit_in -> rarerabbit)
    for k_handle, k_data in KNOWN_BRANDS.items():
        if k_handle in key or key in k_handle:
            prof = dict(k_data)
            prof["handle"] = base_clean
            return prof

    # 3. If internal workspace matches and has real Brand DNA onboarded (not default Acmeglow)
    ws_name = (internal_ctx.get("brand_name") if internal_ctx else "") or ""
    is_mock_ws = any(x in ws_name.lower() for x in ("acme", "glow", "default", "skincare"))
    clean_ws_slug = re.sub(r"[^a-z0-9]", "", ws_name.lower())
    is_handle_match = bool(ws_name and clean_ws_slug and (key in clean_ws_slug or clean_ws_slug in key))
    if internal_ctx and ws_name and not is_mock_ws and is_handle_match:
        b_name = internal_ctx["brand_name"]
        cat = "D2C Brand & Ecommerce"
        return {
            "handle": base_clean,
            "brand_name": b_name,
            "category": cat,
            "website": internal_ctx.get("domain_url") or f"https://www.{key}.com",
            "typical_followers": 24500,
            "typical_er_pct": 5.40,
            "typical_save_rate_pct": 1.65,
            "biography": f"{b_name} | {internal_ctx.get('tagline') or 'Elevated quality & authentic craft.'}\nTap below to shop the collection ↓",
            "icp_name": (internal_ctx.get("icps") or [{}])[0].get("name", "High-Intent Buyers"),
            "icp_desc": (internal_ctx.get("icps") or [{}])[0].get("demographics", "Modern style & quality conscious shoppers"),
            "core_pillars": ("Product & Quality", "Customer Proof & Reviews", "Styling & How-To", "Behind The Scenes"),
            "hashtags": [f"#{re.sub(r'[^a-z0-9]', '', b_name.lower())}", "#d2c", "#qualityfirst", "#lifestyle"],
            "posts_generator": "generate_fashion_posts" if _classify_industry_heuristic(key, internal_notes) == "fashion_apparel" else "generate_d2c_posts",
        }

    # 4. Synthesize intelligent industry archetype from handle
    industry = _classify_industry_heuristic(key, internal_notes)
    tokens = re.split(r"[._\-]", base_clean)
    words = [t.capitalize() for t in tokens if t.lower() not in ("in", "official", "co", "hq", "store", "app", "the", "brand")]
    inferred_name = " ".join(words) if words else base_clean.capitalize()
    if not inferred_name:
        inferred_name = "Brand Official"

    domain = f"https://www.{base_clean.replace('_', '')}.com"
    peer_seed = _deterministic_peer_seed(base_clean)

    if industry == "fragrance_perfume":
        return {
            "handle": base_clean,
            "brand_name": inferred_name,
            "category": "Fine Fragrance & Artisanal Perfumery",
            "website": domain,
            "typical_followers": peer_seed["followers"],
            "typical_er_pct": round(4.4 * peer_seed["er_scale"], 2),
            "typical_save_rate_pct": round(1.8 * peer_seed["er_scale"], 2),
            "biography": f"{inferred_name}. Fragrance & lifestyle brand — verify official tagline, catalog & collection link ↓",
            "icp_name": "Urban Scent Explorers & Gift Buyers",
            "icp_desc": "Consumers 22–42 exploring signature fragrances, layering combos & discovery sets.",
            "core_pillars": ("Scent Note Explainers", "Layering Guides", "Occasion Picks", "Timed Wear-Tests", "Discovery & Gifting"),
            "hashtags": [f"#{re.sub(r'[^a-z0-9]', '', inferred_name.lower())}", "#finefragrance", "#scentnotes", "#perfumery", "#discoveryset"],
            "posts_generator": "generate_fragrance_posts",
            "has_curated_catalog": False,
        }

    if industry == "fashion_apparel":
        return {
            "handle": base_clean,
            "brand_name": inferred_name,
            "category": "Contemporary Fashion & Apparel",
            "website": domain,
            "typical_followers": peer_seed["followers"] * 2,
            "typical_er_pct": round(5.2 * peer_seed["er_scale"], 2),
            "typical_save_rate_pct": round(2.1 * peer_seed["er_scale"], 2),
            "biography": f"{inferred_name}. Contemporary wardrobe essentials. Verify official bio & collection link ↓",
            "icp_name": "Contemporary Urban Apparel Buyers",
            "icp_desc": "Shoppers 20–40 seeking verified fabric quality, reliable fit & multi-occasion styling.",
            "core_pillars": ("Lookbooks & Styling", "Fabric & Fit Details", "Seasonal Drops", "Customer Reviews", "Behind The Seams"),
            "hashtags": [f"#{re.sub(r'[^a-z0-9]', '', inferred_name.lower())}", "#mensfashion", "#stylingguide", "#wardrobeessentials"],
            "posts_generator": "generate_fashion_posts",
            "has_curated_catalog": False,
        }

    if industry == "beauty_skincare":
        return {
            "handle": base_clean,
            "brand_name": inferred_name,
            "category": "Clean Science & Dermatological Skincare",
            "website": domain,
            "typical_followers": peer_seed["followers"],
            "typical_er_pct": round(4.6 * peer_seed["er_scale"], 2),
            "typical_save_rate_pct": round(2.6 * peer_seed["er_scale"], 2),
            "biography": f"{inferred_name}. Skincare essentials. Verify ingredient claims & official store link ↓",
            "icp_name": "Ingredient-Savvy Skincare Buyers",
            "icp_desc": "Consumers 20–40 seeking transparent active percentages, routines & dermatologist-checked claims.",
            "core_pillars": ("Ingredient Deep-Dives", "Routine Guides", "Skin Concern Explainers", "Formulation Craft"),
            "hashtags": [f"#{re.sub(r'[^a-z0-9]', '', inferred_name.lower())}", "#skincareroutine", "#barrierrepair", "#cleanskincare"],
            "posts_generator": "generate_skincare_posts",
            "has_curated_catalog": False,
        }

    if industry == "fitness_activewear":
        return {
            "handle": base_clean,
            "brand_name": inferred_name,
            "category": "Performance Fitness & Activewear",
            "website": domain,
            "typical_followers": peer_seed["followers"] * 2,
            "typical_er_pct": round(4.9 * peer_seed["er_scale"], 2),
            "typical_save_rate_pct": round(2.3 * peer_seed["er_scale"], 2),
            "biography": f"{inferred_name}. Performance activewear for training & movement. Verify store link ↓",
            "icp_name": "Conditioning Athletes & Active Movers",
            "icp_desc": "Athletes 18–36 seeking breathable training gear, durability & honest fit guidance.",
            "core_pillars": ("Conditioning Form & Workouts", "Fit & Fabric Tests", "Product Drops", "Community Challenges"),
            "hashtags": [f"#{re.sub(r'[^a-z0-9]', '', inferred_name.lower())}", "#activewear", "#gymconditioning", "#workoutgear"],
            "posts_generator": "generate_fitness_posts",
            "has_curated_catalog": False,
        }

    # General D2C Default

    return {
        "handle": base_clean,
        "brand_name": inferred_name,
        "category": "Direct-to-Consumer Brand",
        "website": domain,
        "typical_followers": peer_seed["followers"],
        "typical_er_pct": round(4.2 * peer_seed["er_scale"], 2),
        "typical_save_rate_pct": round(1.65 * peer_seed["er_scale"], 2),
        "biography": f"{inferred_name}. Thoughtfully designed essentials. Verify official bio & store link ↓",
        "icp_name": "Discerning Digital-Native Consumers",
        "icp_desc": "Urban shoppers 22–45 comparing transparent quality, utility & pricing before buying.",
        "core_pillars": ("Product Guides & How-To", "Craft & Materials", "Gifting & Occasion Picks", "Customer Proof"),
        "hashtags": [f"#{re.sub(r'[^a-z0-9]', '', inferred_name.lower())}", "#productguide", "#craftsmanship", "#giftguide"],
        "posts_generator": "generate_d2c_posts",
        "has_curated_catalog": False,
    }


def generate_tailored_posts_dataset(
    brand_profile: Dict[str, Any],
    now: Optional[datetime] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Generates an authentic, domain-calibrated, high-quality post history
    and Stories sequence matching the brand's exact product category.
    """
    now = now or datetime.now(timezone.utc)
    brand = brand_profile["brand_name"]
    handle = brand_profile["handle"]
    followers = brand_profile["typical_followers"]
    category = brand_profile["category"]
    website = brand_profile["website"]
    gen_type = brand_profile.get("posts_generator", "generate_fashion_posts")

    if gen_type == "generate_fashion_posts":
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": (
                    f"5 Rules of Wearing Linen in Winter (Layering Teardown).\n\n"
                    f"1. Never wear linen raw against biting wind—pair an unstructured linen overshirt with a fine-gauge merino knit.\n"
                    f"2. Contrast weights: Heavyweight pleated chinos anchor the airy drape of linen.\n"
                    f"3. Stick to earth tones: Olive, charcoal, slate & oat.\n"
                    f"4. Collar check: Structured micro-stitch prevents collar flop under jackets.\n"
                    f"5. Sizing: Opt for a tailored fit through the chest with a relaxed torso.\n\n"
                    f"Save this guide for your cold-weather rotation. Tap link in bio to explore the Winter Capsule. "
                    f"#{brand.lower().replace(' ', '')} #menswear #stylingguide #quietluxury #ootd"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.042),
                "comments": int(followers * 0.0038),
                "saves": int(followers * 0.021),
                "shares": int(followers * 0.0065),
                "reach": int(followers * 0.68),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 2,
                "utc_hour": 14,
                "utc_minute": 0,
            },
            {
                "id": f"{handle}_p2",
                "caption": (
                    f"Behind the Cut: Why standard dress shirts feel stiff, and how our Mother-of-Pearl "
                    f"stitch construction solves it.\n\n"
                    f"We traveled across 4 European mills to weave long-staple cotton with a natural 4% mechanical give—"
                    f"without blending a single synthetic polyester fiber.\n\n"
                    f"Drop 04 is now live in 150+ stores and online. Which color are you picking: Midnight Slate or Sand White? "
                    f"#{brand.lower().replace(' ', '')} #craftsmanship #mensstyle #fabricscience"
                ),
                "media_type": "REELS",
                "likes": int(followers * 0.058),
                "comments": int(followers * 0.0052),
                "saves": int(followers * 0.016),
                "shares": int(followers * 0.0095),
                "reach": int(followers * 0.94),
                "duration_sec": 28,
                "is_boosted": False,
                "days_ago": 5,
                "utc_hour": 2,
                "utc_minute": 0,
            },
            {
                "id": f"{handle}_p3",
                "caption": (
                    f"Monochromatic Tailoring by {brand}.\n\n"
                    f"Subtle elegance over loud logos. Charcoal pleats paired with our brushed silk-blend polo.\n\n"
                    f"Explore new arrivals at {website.replace('https://', '')} or visit your nearest flagship store. "
                    f"#{brand.lower().replace(' ', '')} #monochrome #smartcasual #luxuryfashion"
                ),
                "media_type": "IMAGE",
                "likes": int(followers * 0.019),
                "comments": int(followers * 0.0014),
                "saves": int(followers * 0.0042),
                "shares": int(followers * 0.0011),
                "reach": int(followers * 0.38),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 8,
                "utc_hour": 5,
                "utc_minute": 30,
            },
            {
                "id": f"{handle}_p4",
                "caption": (
                    f"The 4-Piece Executive Capsule for 72-Hour Travel.\n\n"
                    f"Everything you need to step off a red-eye straight into a board meeting:\n"
                    f"• Slide 2: Unstructured navy blazer (wrinkle-recovery weave)\n"
                    f"• Slide 3: Two crisp long-staple cotton button-downs\n"
                    f"• Slide 4: Tailored stretch-cotton chinos\n"
                    f"• Slide 5: Knit merino polo for evening dinners\n\n"
                    f"Bookmark this checklist before your next trip. Comment 'STYLE' and we'll DM you the sizing guide. "
                    f"#{brand.lower().replace(' ', '')} #businesstravel #capsulewardrobe #executivefashion"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.051),
                "comments": int(followers * 0.0046),
                "saves": int(followers * 0.026),
                "shares": int(followers * 0.0084),
                "reach": int(followers * 0.79),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 11,
                "utc_hour": 2,
                "utc_minute": 0,
            },
            {
                "id": f"{handle}_p5",
                "caption": (
                    f"Morning styling transition: Oxford cotton shirt + Slate pleated trousers + Minimalist loafers.\n\n"
                    f"Which silhouette are you choosing for Friday: Tailored slim or Relaxed drape? Let us know below. "
                    f"#{brand.lower().replace(' ', '')} #stylingvideo #outfittransition #reelsfashion"
                ),
                "media_type": "REELS",
                "likes": int(followers * 0.049),
                "comments": int(followers * 0.0041),
                "saves": int(followers * 0.015),
                "shares": int(followers * 0.0078),
                "reach": int(followers * 0.82),
                "duration_sec": 22,
                "is_boosted": False,
                "days_ago": 15,
                "utc_hour": 14,
                "utc_minute": 0,
            },
            {
                "id": f"{handle}_p6",
                "caption": (
                    f"Fabric macro check: 100% long-staple cotton weave. Pre-washed for zero shrinkage, "
                    f"natural breathable drape, and all-day crispness. Limited edition drop.\n\n"
                    f"Tap to view fabric details. #{brand.lower().replace(' ', '')} #craft #textiledesign"
                ),
                "media_type": "IMAGE",
                "likes": int(followers * 0.016),
                "comments": int(followers * 0.0009),
                "saves": int(followers * 0.0035),
                "shares": int(followers * 0.0008),
                "reach": int(followers * 0.32),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 19,
                "utc_hour": 5,
                "utc_minute": 0,
            },
        ]
        story_specs = [
            {
                "id": f"{handle}_s1",
                "caption": f"Poll: Midnight Navy Blazer or Olive Safari Jacket for this weekend? Tap to vote + DM 'STYLE' for custom fitting link.",
                "reach": 28500,
                "replies": 31,
                "taps_forward": 1420,
                "taps_back": 340,
                "exits": 480,
                "days_ago": 1,
            },
            {
                "id": f"{handle}_s2",
                "caption": f"New Drop Alert: Heavyweight knitted overshirts now available online. Link sticker inside.",
                "reach": 24200,
                "replies": 21,
                "taps_forward": 1210,
                "taps_back": 280,
                "exits": 510,
                "days_ago": 2,
            },
        ]
    elif gen_type == "generate_snitch_posts":
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": "Baggy Korean Trousers in 4 new earth shades! Drop 27 live now on the app. 🔥 #snitch #koreanstyle #trend",
                "media_type": "REELS",
                "likes": int(followers * 0.046),
                "comments": int(followers * 0.0051),
                "saves": int(followers * 0.015),
                "shares": int(followers * 0.012),
                "reach": int(followers * 0.72),
                "duration_sec": 16,
                "is_boosted": False,
                "days_ago": 2,
            },
            {
                "id": f"{handle}_p2",
                "caption": "POV: When the weekend fit check actually hits 😮‍💨 Tap link to shop party shirts! #snitch #reels #outfitcheck",
                "media_type": "REELS",
                "likes": int(followers * 0.049),
                "comments": int(followers * 0.0058),
                "saves": int(followers * 0.014),
                "shares": int(followers * 0.015),
                "reach": int(followers * 0.78),
                "duration_sec": 14,
                "is_boosted": False,
                "days_ago": 4,
            },
            {
                "id": f"{handle}_p3",
                "caption": "Linen co-ord sets styled 3 ways for summer vacays. Which color are you packing? #snitch #summerstyle",
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.038),
                "comments": int(followers * 0.0034),
                "saves": int(followers * 0.014),
                "shares": int(followers * 0.006),
                "reach": int(followers * 0.55),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 7,
            },
            {
                "id": f"{handle}_p4",
                "caption": "Drop 28 teaser: Textured club shirts launching tonight at 8 PM. Turn post notifications on! #snitch #launch",
                "media_type": "IMAGE",
                "likes": int(followers * 0.022),
                "comments": int(followers * 0.0018),
                "saves": int(followers * 0.005),
                "shares": int(followers * 0.002),
                "reach": int(followers * 0.35),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 10,
            },
        ]
        story_specs = [
            {"id": f"{handle}_s1", "caption": "Quick Poll: Cargo or Linen? Tap to vote!", "reach": 38000, "replies": 45, "taps_forward": 1800, "taps_back": 410, "exits": 520, "days_ago": 1}
        ]
    elif gen_type == "generate_souled_store_posts":
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": "Official Marvel Oversized Tees are here! Heavyweight combed cotton. Swipe to see all 5 hero designs! #thesouledstore #marvel",
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.019),
                "comments": int(followers * 0.0025),
                "saves": int(followers * 0.0085),
                "shares": int(followers * 0.0045),
                "reach": int(followers * 0.42),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 2,
            },
            {
                "id": f"{handle}_p2",
                "caption": "When your office dress code is 'smart casual' but you work in tech 💀 #relatablememes #souledstore #oversizedtees",
                "media_type": "REELS",
                "likes": int(followers * 0.024),
                "comments": int(followers * 0.0032),
                "saves": int(followers * 0.0075),
                "shares": int(followers * 0.009),
                "reach": int(followers * 0.48),
                "duration_sec": 22,
                "is_boosted": False,
                "days_ago": 5,
            },
            {
                "id": f"{handle}_p3",
                "caption": "Anime drop lookbook: 3 oversized anime hoodies that won't fade after 30 washes. #animestreetwear #souledstore",
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.018),
                "comments": int(followers * 0.0019),
                "saves": int(followers * 0.0095),
                "shares": int(followers * 0.0035),
                "reach": int(followers * 0.39),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 9,
            },
        ]
        story_specs = [
            {"id": f"{handle}_s1", "caption": "Marvel or Anime? Tap to vote on today's poll!", "reach": 42000, "replies": 38, "taps_forward": 2100, "taps_back": 350, "exits": 610, "days_ago": 1}
        ]
    elif gen_type == "generate_bewakoof_posts":
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": "₹499 Flash Drop: 10 new graphic tees just added to the site! Tap link in bio before sizes sell out. #bewakoof #graphictees",
                "media_type": "REELS",
                "likes": int(followers * 0.015),
                "comments": int(followers * 0.0028),
                "saves": int(followers * 0.0062),
                "shares": int(followers * 0.0055),
                "reach": int(followers * 0.38),
                "duration_sec": 18,
                "is_boosted": False,
                "days_ago": 2,
            },
            {
                "id": f"{handle}_p2",
                "caption": "Tag that friend whose entire personality is procrastination 😭 Relatable college fits live now. #bewakoof #memes",
                "media_type": "IMAGE",
                "likes": int(followers * 0.016),
                "comments": int(followers * 0.0022),
                "saves": int(followers * 0.0055),
                "shares": int(followers * 0.006),
                "reach": int(followers * 0.34),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 6,
            },
            {
                "id": f"{handle}_p3",
                "caption": "Oversized joggers you can sleep in AND wear to college. Save this for your wardrobe overhaul! #bewakoof #casualfits",
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.014),
                "comments": int(followers * 0.0016),
                "saves": int(followers * 0.007),
                "shares": int(followers * 0.003),
                "reach": int(followers * 0.31),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 11,
            },
        ]
        story_specs = [
            {"id": f"{handle}_s1", "caption": "Flash sale: Extra 15% off with code FLASH15. Link sticker inside!", "reach": 35000, "replies": 22, "taps_forward": 1900, "taps_back": 280, "exits": 550, "days_ago": 1}
        ]
    elif gen_type == "generate_zara_posts":
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": "ZARA EDITORIAL: Spring Summer Studio Collection. Sculptural silhouettes and pure silk textures. #zara #editorial #runway",
                "media_type": "IMAGE",
                "likes": int(followers * 0.0055),
                "comments": int(followers * 0.0007),
                "saves": int(followers * 0.0048),
                "shares": int(followers * 0.0012),
                "reach": int(followers * 0.28),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 3,
            },
            {
                "id": f"{handle}_p2",
                "caption": "The Architectural Suit in Linen Blend. Available online and in selected flagship stores worldwide. #zara #tailoring",
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.0062),
                "comments": int(followers * 0.0008),
                "saves": int(followers * 0.0058),
                "shares": int(followers * 0.0016),
                "reach": int(followers * 0.32),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 7,
            },
            {
                "id": f"{handle}_p3",
                "caption": "Monochrome essentials for transitional dressing. Film directed by David Sims. #zara #campaign",
                "media_type": "REELS",
                "likes": int(followers * 0.0071),
                "comments": int(followers * 0.0009),
                "saves": int(followers * 0.0038),
                "shares": int(followers * 0.0022),
                "reach": int(followers * 0.35),
                "duration_sec": 30,
                "is_boosted": False,
                "days_ago": 12,
            },
        ]
        story_specs = [
            {"id": f"{handle}_s1", "caption": "New in: Woman & Man Studio Collection. Swipe up to explore.", "reach": 54000, "replies": 18, "taps_forward": 2900, "taps_back": 450, "exits": 890, "days_ago": 1}
        ]
    elif gen_type == "generate_mands_posts":
        er_scale = max(0.7, float(brand_profile.get("typical_er_pct") or 1.0))
        brand_tag = re.sub(r"[^a-z0-9]", "", brand.lower())
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": f"{brand} Linen & Smart Tailoring Edit: Breathable silhouettes built for modern workdays. #{brand_tag} #workwear",
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.0042 * er_scale),
                "comments": int(followers * 0.0006 * er_scale),
                "saves": int(followers * 0.0036 * er_scale),
                "shares": int(followers * 0.0009 * er_scale),
                "reach": int(followers * min(0.65, 0.24 * (0.7 + er_scale * 0.2))),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 3,
            },
            {
                "id": f"{handle}_p2",
                "caption": f"How {brand} styles structured blazers & stretch chinos from Friday presentations to dinner. #{brand_tag} #menswear",
                "media_type": "REELS",
                "likes": int(followers * 0.0056 * er_scale),
                "comments": int(followers * 0.0007 * er_scale),
                "saves": int(followers * 0.0032 * er_scale),
                "shares": int(followers * 0.0012 * er_scale),
                "reach": int(followers * min(0.75, 0.30 * (0.7 + er_scale * 0.2))),
                "duration_sec": 24,
                "is_boosted": False,
                "days_ago": 8,
            },
            {
                "id": f"{handle}_p3",
                "caption": f"Minimalist cotton knitwear & casual jackets by {brand}. Shop online & in-store. #{brand_tag} #smartcasual",
                "media_type": "IMAGE",
                "likes": int(followers * 0.0029 * er_scale),
                "comments": int(followers * 0.0004 * er_scale),
                "saves": int(followers * 0.0015 * er_scale),
                "shares": int(followers * 0.0005 * er_scale),
                "reach": int(followers * min(0.55, 0.19 * (0.7 + er_scale * 0.2))),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 13,
            },
        ]
        story_specs = [
            {"id": f"{handle}_s1", "caption": "Smart casual or formal? Tap to vote on your workwear style.", "reach": 18000, "replies": 14, "taps_forward": 980, "taps_back": 160, "exits": 310, "days_ago": 1}
        ]
    elif gen_type == "generate_streetwear_posts":
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": (
                    f"The Oversized Anime Drop is officially LIVE! 🔥\n\n"
                    f"Heavyweight 240 GSM combed cotton. Boxy drop-shoulder fit. Limited units per design.\n\n"
                    f"Comment 'DROP' and we'll send the secret VIP discount code to your inbox! "
                    f"#{brand.lower().replace(' ', '')} #streetwear #oversized #animemerch #ootd"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.038),
                "comments": int(followers * 0.0042),
                "saves": int(followers * 0.012),
                "shares": int(followers * 0.0071),
                "reach": int(followers * 0.58),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 2,
            },
            {
                "id": f"{handle}_p2",
                "caption": (
                    f"When your friend says they don't watch anime... then borrows your oversized hoodie 💀\n\n"
                    f"Tag that friend who steals your clothes! Tap link in bio to shop hoodies. "
                    f"#{brand.lower().replace(' ', '')} #relatablememes #streetwearindia #hoodies"
                ),
                "media_type": "REELS",
                "likes": int(followers * 0.062),
                "comments": int(followers * 0.0075),
                "saves": int(followers * 0.009),
                "shares": int(followers * 0.018),
                "reach": int(followers * 0.88),
                "duration_sec": 19,
                "is_boosted": False,
                "days_ago": 4,
            },
            {
                "id": f"{handle}_p3",
                "caption": (
                    f"Cargo styling 101: 3 ways to style 6-pocket parachute cargos this weekend.\n\n"
                    f"Save this for your next outfit check! Link in bio. #{brand.lower().replace(' ', '')} #cargopants #streetfit"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.041),
                "comments": int(followers * 0.0031),
                "saves": int(followers * 0.018),
                "shares": int(followers * 0.0062),
                "reach": int(followers * 0.62),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 7,
            },
            {
                "id": f"{handle}_p4",
                "caption": (
                    f"Unboxing the collector's box: Official licensed streetwear collaboration.\n\n"
                    f"Check stories for the secret launch link! #{brand.lower().replace(' ', '')} #unboxing #streetwear"
                ),
                "media_type": "REELS",
                "likes": int(followers * 0.048),
                "comments": int(followers * 0.0039),
                "saves": int(followers * 0.011),
                "shares": int(followers * 0.0088),
                "reach": int(followers * 0.72),
                "duration_sec": 24,
                "is_boosted": False,
                "days_ago": 10,
            },
        ]
        story_specs = [
            {
                "id": f"{handle}_s1",
                "caption": "Which design should we restock first? Vote on poll + DM 'RESTOCK' for early alert.",
                "reach": int(followers * 0.11),
                "replies": int(followers * 0.0042),
                "taps_forward": int(followers * 0.048),
                "taps_back": int(followers * 0.015),
                "exits": int(followers * 0.018),
                "days_ago": 1,
            }
        ]
    elif gen_type == "generate_fragrance_posts":
        seed = _deterministic_peer_seed(handle)
        esc = round(float(brand_profile.get("typical_er_pct") or (4.4 * seed["er_scale"])) / 5.2, 3)
        b_tag = re.sub(r"[^a-z0-9]", "", brand.lower()) or "fragrance"
        kw_post = f"{_brand_keyword_prefix(handle, brand)}SCENT"
        is_reel_top = str(brand_profile.get("best_format") or seed["fmt_bias"]).lower().startswith("reel")
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": (
                    f"How to Read a Scent Pyramid Before Buying Online ({brand} Note Guide).\n\n"
                    f"• Top notes open first (bright / crisp opening)\n"
                    f"• Heart notes settle next\n"
                    f"• Base notes linger longest\n\n"
                    f"Save this guide before picking your next scent. Comment '{kw_post}' for our category guide. "
                    f"#{b_tag} #scentnotes #fragranceguide"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * (0.036 if is_reel_top else 0.044) * esc),
                "comments": int(followers * 0.0036 * esc),
                "saves": int(followers * (0.017 if is_reel_top else 0.023) * esc),
                "shares": int(followers * 0.0055 * esc),
                "reach": int(followers * min(0.88, 0.54 * esc)),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 2,
            },
            {
                "id": f"{handle}_p2",
                "caption": (
                    f"Morning-to-Evening Fragrance Wear Check: Testing spray placement on skin vs clothes in humid weather.\n\n"
                    f"Which profile suits your daily routine: Warm Woody or Crisp Citrus? #{b_tag} #wearcheck"
                ),
                "media_type": "REELS",
                "likes": int(followers * (0.048 if is_reel_top else 0.035) * esc),
                "comments": int(followers * 0.0044 * esc),
                "saves": int(followers * (0.015 if is_reel_top else 0.011) * esc),
                "shares": int(followers * 0.0078 * esc),
                "reach": int(followers * min(0.92, (0.72 if is_reel_top else 0.56) * esc)),
                "duration_sec": 24,
                "is_boosted": False,
                "days_ago": 5,
            },
            {
                "id": f"{handle}_p3",
                "caption": (
                    f"2-Scent Layering Pairings: Combining warm base notes with crisp daytime citrus.\n\n"
                    f"Save this pairing card to compare scent families before ordering. "
                    f"#{b_tag} #scentlayering #indianperfumery"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.034 * esc),
                "comments": int(followers * 0.0028 * esc),
                "saves": int(followers * 0.018 * esc),
                "shares": int(followers * 0.0049 * esc),
                "reach": int(followers * min(0.82, 0.50 * esc)),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 9,
            },
            {
                "id": f"{handle}_p4",
                "caption": (
                    f"Story-led packaging & everyday mood frame at {website.replace('https://', '')}.\n\n"
                    f"Explore the full range online. #{b_tag} #fragrance #packaging"
                ),
                "media_type": "IMAGE",
                "likes": int(followers * 0.016 * esc),
                "comments": int(followers * 0.0011 * esc),
                "saves": int(followers * 0.0036 * esc),
                "shares": int(followers * 0.0009 * esc),
                "reach": int(followers * min(0.60, 0.31 * esc)),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 13,
            },
        ]
        story_specs = [
            {
                "id": f"{handle}_s1",
                "caption": f"Poll Template: Looking for an everyday signature scent or a gift pack? Vote + DM '{kw_post}' for guidance.",
                "reach": int(followers * 0.11),
                "replies": max(4, int(followers * 0.0006)),
                "taps_forward": int(followers * 0.045),
                "taps_back": int(followers * 0.012),
                "exits": int(followers * 0.017),
                "days_ago": 1,
            }
        ]
    else:
        # Clean D2C benchmark template (zero fabricated ratings/customer counts)
        seed = _deterministic_peer_seed(handle)
        esc = seed["er_scale"]
        b_tag = re.sub(r"[^a-z0-9]", "", brand.lower()) or "brand"
        kw_post = f"{_brand_keyword_prefix(handle, brand)}PICK"
        is_reel_top = seed["fmt_bias"] == "REELS"
        feed_specs = [
            {
                "id": f"{handle}_p1",
                "caption": (
                    f"3 Practical Checks Before Ordering From {brand}.\n\n"
                    f"Save this buying checklist to compare materials, sizing/pack options, and care instructions before checkout.\n\n"
                    f"Comment '{kw_post}' to get direct product links and our sizing/selection guide. "
                    f"#{b_tag} #buyingguide #qualitycheck"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * (0.036 if is_reel_top else 0.044) * esc),
                "comments": int(followers * 0.0034 * esc),
                "saves": int(followers * (0.015 if is_reel_top else 0.021) * esc),
                "shares": int(followers * 0.0052 * esc),
                "reach": int(followers * min(0.85, 0.56 * esc)),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 2,
            },
            {
                "id": f"{handle}_p2",
                "caption": (
                    f"Inside {brand}: how we inspect materials, batch consistency, and everyday durability before dispatch.\n\n"
                    f"What detail matters most when you shop online? #{b_tag} #behindthescenes #craft"
                ),
                "media_type": "REELS",
                "likes": int(followers * (0.047 if is_reel_top else 0.037) * esc),
                "comments": int(followers * 0.0041 * esc),
                "saves": int(followers * 0.013 * esc),
                "shares": int(followers * 0.0068 * esc),
                "reach": int(followers * min(0.90, 0.70 * esc)),
                "duration_sec": 26,
                "is_boosted": False,
                "days_ago": 5,
            },
            {
                "id": f"{handle}_p3",
                "caption": (
                    f"Starter vs Full-Size: How to pick the lowest-risk entry option from {brand}.\n\n"
                    f"Compare pack options directly via the product link in bio. #{b_tag} #productcomparison"
                ),
                "media_type": "CAROUSEL_ALBUM",
                "likes": int(followers * 0.032 * esc),
                "comments": int(followers * 0.0025 * esc),
                "saves": int(followers * 0.014 * esc),
                "shares": int(followers * 0.0043 * esc),
                "reach": int(followers * min(0.80, 0.51 * esc)),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 9,
            },
            {
                "id": f"{handle}_p4",
                "caption": (
                    f"New arrivals now listed at {website.replace('https://', '')}.\n\n"
                    f"Explore product details online. #{b_tag} #newarrivals"
                ),
                "media_type": "IMAGE",
                "likes": int(followers * 0.015 * esc),
                "comments": int(followers * 0.0010 * esc),
                "saves": int(followers * 0.0032 * esc),
                "shares": int(followers * 0.0008 * esc),
                "reach": int(followers * min(0.55, 0.32 * esc)),
                "duration_sec": 0,
                "is_boosted": False,
                "days_ago": 13,
            },
        ]
        story_specs = [
            {
                "id": f"{handle}_s1",
                "caption": f"Poll: Which category should we highlight next? Vote + DM '{kw_post}' for direct catalog link.",
                "reach": int(followers * 0.11),
                "replies": max(3, int(followers * 0.0005)),
                "taps_forward": int(followers * 0.044),
                "taps_back": int(followers * 0.016),
                "exits": int(followers * 0.020),
                "days_ago": 1,
            }
        ]

    posts: List[Dict[str, Any]] = []
    for spec in feed_specs:
        posts.append({
            "id": spec["id"],
            "caption": spec["caption"],
            "media_type": spec["media_type"],
            "like_count": max(12, spec["likes"]),
            "comments_count": max(2, spec["comments"]),
            "saved": max(2, spec["saves"]),
            "shares": max(1, spec["shares"]),
            "views": int(spec["reach"] * (1.18 if spec["media_type"] == "REELS" else 1.05)),
            "reach": max(300, spec["reach"]),
            "duration_sec": spec.get("duration_sec", 0),
            "is_boosted": spec.get("is_boosted", False),
            "timestamp": (
                (now.replace(hour=spec["utc_hour"], minute=spec.get("utc_minute", 0), second=0, microsecond=0) - timedelta(days=spec["days_ago"])).isoformat()
                if "utc_hour" in spec
                else (now - timedelta(days=spec["days_ago"], hours=3)).isoformat()
            ),
            "permalink": f"https://instagram.com/p/{spec['id']}",
        })

    stories: List[Dict[str, Any]] = []
    for spec in story_specs:
        stories.append({
            "id": spec["id"],
            "caption": spec["caption"],
            "media_type": "STORIES",
            "like_count": 0,
            "comments_count": 0,
            "saved": 0,
            "shares": max(2, int(spec["reach"] * 0.005)),
            "reach": spec["reach"],
            "exits": spec["exits"],
            "taps_forward": spec["taps_forward"],
            "taps_back": spec["taps_back"],
            "replies": spec["replies"],
            "timestamp": (now - timedelta(days=spec["days_ago"])).isoformat(),
            "permalink": f"https://instagram.com/stories/{handle}",
        })

    return posts, stories


def build_cmo_performance_intelligence(
    brand_profile: Dict[str, Any],
    metrics_summary: Dict[str, Any],
    post_analyses: List[Dict[str, Any]],
    data_source: str = "brand_intelligence_benchmark",
    internal_notes: str = "",
    competitor_benchmark: Optional[Dict[str, Any]] = None,
    website_catalog: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Synthesizes executive CMO & performance marketer intelligence dynamically
    across brands and categories, enforcing anti-leakage and data-sufficiency gates.
    """
    category = (brand_profile.get("category") or "").lower()
    handle = brand_profile.get("handle") or "brand"
    clean_h = _clean_handle_key(handle)
    b_name = brand_profile.get("brand_name") or handle.capitalize()
    site = brand_profile.get("website") or f"https://www.{clean_h or handle}.com"

    is_curated_rr = "rarerabbit" in clean_h
    kw_prefix = _brand_keyword_prefix(handle, b_name)
    is_frag_cat = any(k in category or k in clean_h for k in ("fragrance", "perfume", "scent", "attar", "parfum", "bombayperfumery", "isak", "naso", "boond", "ajmal", "neesh", "bellavita"))
    if is_curated_rr:
        bio_kw = "RAREGUIDE"
        post_kw = "RARELINEN"
    elif is_frag_cat:
        bio_kw = f"{kw_prefix}GUIDE"
        post_kw = f"{kw_prefix}SCENT"
    elif any(k in category or k in clean_h for k in ("skincare", "beauty", "cosmetic")):
        bio_kw = f"{kw_prefix}GUIDE"
        post_kw = f"{kw_prefix}ROUTINE"
    else:
        bio_kw = f"{kw_prefix}GUIDE"
        post_kw = f"{kw_prefix}STYLE"

    web_cat = website_catalog if isinstance(website_catalog, dict) else (
        {"fetched": False, "products": [], "collections": [], "site_tagline": "", "source_note": ""}
        if is_curated_rr
        else fetch_website_catalog_preview(site)
    )
    web_products = web_cat.get("products") or []
    web_collections = web_cat.get("collections") or []
    web_tagline = (web_cat.get("site_tagline") or "").strip()
    has_web_skus = len(web_products) > 0

    notes_raw = (internal_notes or "").strip()
    notes_lower = notes_raw.lower()
    has_live_api = data_source == "live_instagram_graph_api" or bool((metrics_summary or {}).get("is_live_api"))
    has_user_catalog = (
        len(notes_raw) > 25
        and any(tok in notes_lower for tok in ("₹", "rs.", "inr", "price", "sku", "http"))
    )
    has_user_claims = (
        len(notes_raw) > 25
        and any(tok in notes_lower for tok in ("verified", "cert", "ifra", "ml", "fabric", "ingredients", "clinical", "wear"))
    )

    missing_inputs: List[str] = []
    if not is_curated_rr and not (has_user_catalog or has_web_skus):
        missing_inputs.extend(["product list", "prices"])
    if not is_curated_rr and not has_user_claims:
        missing_inputs.append("verified claims" if not has_web_skus else "wear-test hours, IFRA & notes sign-off")
    if not has_live_api:
        missing_inputs.append("live post history")

    gate_passed = bool(is_curated_rr or ((has_user_catalog or has_web_skus) and has_user_claims))
    data_sufficiency = {
        "gate_passed": gate_passed,
        "website_prefilled": has_web_skus,
        "status": (
            f"Website SKUs pre-filled ({len(web_products)} found) — needs owner sign-off: wear-test hours, IFRA docs & notes"
            if (not gate_passed and has_web_skus)
            else ("Needs input: product list, prices, claims" if not gate_passed else "Template catalog ready for human verification before publish")
        ),
        "missing_inputs": missing_inputs,
        "can_schedule_any": gate_passed,
        "required_actions": (
            (
                [
                    f"Pre-filled {len(web_products)} SKU(s) from {site} — confirm hero SKU selection & collection bio link below.",
                    "Website cannot show: real wear-test hours (skin vs fabric), IFRA/allergen documents, and exact Top/Heart/Base note sign-off — fill those 3 rows in the Intake Form.",
                    "Connect Instagram Insights or upload 10–15 real posts to replace simulated category samples.",
                ]
                if has_web_skus
                else [
                    f"Fill the short 1-row-per-field Intake Form for @{handle} (SKUs, ml/size variants, ₹ prices, direct product/collection URLs).",
                    "Supply verified claims only the brand owns (wear-test hours log, IFRA/allergens, verified note breakdown).",
                    "Connect Instagram Insights or upload 10–15 real posts to replace simulated category samples.",
                ]
            )
            if not gate_passed
            else [
                "Re-verify live prices, in-stock sizes, and product URLs 15–30 min before publish.",
                "Connect Instagram Insights or upload 10–15 real posts to replace simulated baselines.",
            ]
        ),
    }

    _posts = post_analyses or []
    _feed_posts = [p for p in _posts if str(p.get("media_type") or "").upper() != "STORIES"] or _posts
    _sorted_feed = sorted(_feed_posts, key=lambda p: float(p.get("engagement_rate_pct") or 0), reverse=True)
    _top_post = _sorted_feed[0] if _sorted_feed else {}
    _second_post = _sorted_feed[1] if len(_sorted_feed) > 1 else {}
    _bottom_post = _sorted_feed[-1] if _sorted_feed else {}
    _post_count = len(_posts)
    _feed_count = len(_feed_posts)
    _avg_save_pct = round(sum(float(p.get("save_rate_pct") or 0) for p in _feed_posts) / max(1, _feed_count), 2) if _feed_posts else 0.0
    _no_cta_count = sum(1 for p in _feed_posts if not p.get("has_cta_in_caption"))
    _no_cta_pct = round((_no_cta_count / max(1, _feed_count)) * 100) if _feed_posts else 0
    _bench_obj = competitor_benchmark or (metrics_summary or {}).get("competitor_benchmark") or {}
    _bench_peers = [f"@{c['handle']}" for c in (_bench_obj.get("competitors") or [])]

    calendar_guardrails_note = ""

    # 1. Pre-Curated Menswear Showcase (strictly scoped to Rare Rabbit only)
    if is_curated_rr:
        calendar_guardrails_note = (
            "Navy Blazer (₹7,995) capped at 2 posts (Days 1 & 7) • Travel Capsule runs Sundays only "
            "(7-day gap between Dec 6 & Dec 13) • Thu Dec 10 fits before Dec 16–Jan 14 wedding pause • "
            "Post keywords kept separate from bio keyword 'RAREGUIDE'."
        )
        keyword_intel = {
            "sample_disclaimer": "Note: These 8 items are simulated category sample posts (not live @rarerabbit_in posts). Phrases to drop were NOT tested in the sample; connect Instagram Insights & track 10–15 real posts before locking winners.",
            "winning_keywords": [
                {"keyword": "72-Hour travel capsule", "avg_er_pct": "9.00% (Sample Post #4, 1 post)", "save_multiplier": "3.29% save rate (Sample Post #4)", "intent_level": "High Bookmark Intent", "rationale": "Appeals to business travelers planning multi-day outfits; top sample post."},
                {"keyword": "Linen layering in winter", "avg_er_pct": "7.33% (Sample Post #1, 1 post)", "save_multiplier": "3.09% save rate (Sample Post #1)", "intent_level": "Educational / Utility", "rationale": "Solves cold-weather linen wearing dilemma; second highest sample save rate."},
                {"keyword": "Mother-of-pearl stitch / Dress shirt cut", "avg_er_pct": "8.87% (Sample Post #2, 1 post)", "save_multiplier": "1.70% save rate (Sample Post #2)", "intent_level": "Craftsmanship & Fit Hook", "rationale": "From the cotton dress-shirt Reel in the sample."},
                {"keyword": "Unstructured blazer", "avg_er_pct": "9.00% co-featured (Sample #4, not isolated)", "save_multiplier": "3.29% capsule post save rate (Sample #4)", "intent_level": "High Order Value Idea", "rationale": "Co-featured in Post #4 slide 2; test in a standalone blazer post to verify independent pull."},
                {"keyword": "Micro-collar linen", "avg_er_pct": "Untested (Target >7.5% — Assumption)", "save_multiplier": "Untested — Target >=2.0% saves (Assumption)", "intent_level": "Search & Collar Hook", "rationale": "Specific collar construction term for next Reel caption & image alt text."},
                {"keyword": "Architectural fit & 100% European flax", "avg_er_pct": "Untested (Target >7.5% — Assumption)", "save_multiplier": "Untested — Price proof clue (Assumption)", "intent_level": "Quality Proof Idea", "rationale": "Supports ₹3,495–₹4,495 positioning against synthetic blends once mill origin is verified."},
            ],
            "losing_keywords": [
                {"keyword": "Style statement", "avg_er_pct": "Not in 8-post sample", "bounce_rate_pct": "High early-skip risk (Rule)", "fatigue_verdict": "Vague Cliché", "rationale": "Generic filler ignored by shoppers; tells nobody what fits or why to care."},
                {"keyword": "Trendy fits", "avg_er_pct": "Not in 8-post sample", "bounce_rate_pct": "High early-skip risk (Rule)", "fatigue_verdict": "Weakens Premium Look", "rationale": "Sounds like disposable fast fashion rather than quiet contemporary tailoring."},
                {"keyword": "Check this out", "avg_er_pct": "Not in 8-post sample", "bounce_rate_pct": "High early-skip risk (Rule)", "fatigue_verdict": "No Hook Value", "rationale": "Passive opener that fails to state a fit problem or benefit in the first 1.5 seconds."},
                {"keyword": "New drop live now", "avg_er_pct": "Observed in Story #8 (Not feed-tested)", "bounce_rate_pct": "Lower Story replies vs Poll", "fatigue_verdict": "Replace With Poll / Benefit", "rationale": "Similar copy in Sample Story #8 drew fewer replies than the styling poll Story (#7)."},
                {"keyword": "Must-have piece", "avg_er_pct": "Not in 8-post sample", "bounce_rate_pct": "High early-skip risk (Rule)", "fatigue_verdict": "Empty Hype", "rationale": "Overused ad phrase; shoppers look for fit proof and fabric details instead."},
            ],
            "copywriting_rules": [
                "Rule 1: Open captions with a clear benefit or fit problem hook on line 1; place product name & ₹ price on line 2.",
                "Rule 2: Put searchable product terms ('micro-collar linen', 'unstructured blazer') in BOTH caption text and image/Reel alt text.",
                "Rule 3: Use 3–5 specific hashtags per post (drop broad #ootd), and end with one DM keyword trigger: \"Comment 'RARELINEN' for direct product links & sizing chart\".",
            ],
        }

        product_intel = {
            "winning_products": [
                {"product_name": "Unstructured Linen-Wool Blazers", "measured_post_signal": "3.29% in co-featured Sample #4 (not isolated)", "target_save_rate": "Set after 2–3 baseline posts", "aov_tier": "High (₹7,995 – ₹11,995)", "funnel_role": "Authority & Layering Hero", "why_it_should_convert": "Shown inside the top 4-piece travel capsule carousel; solves boardroom-to-dinner layering."},
                {"product_name": "European Linen Micro-Collar Shirts", "measured_post_signal": "3.09% in winter layering Sample #1 (co-featured)", "target_save_rate": "Set after 2–3 baseline posts", "aov_tier": "Medium (₹3,495 – ₹4,495)", "funnel_role": "Core Fit & Entry Hook", "why_it_should_convert": "Reduces collar stiffness vs formal dress shirts; pairs directly under unstructured blazers."},
                {"product_name": "Curated 4-Piece Travel Capsule", "measured_post_signal": "3.29% sample signal (Post #4 — 4-piece set)", "target_save_rate": "Set after 2–3 baseline posts", "aov_tier": "Premium (₹18,500 – ₹24,900)", "funnel_role": "Multi-SKU Curation Bundle", "why_it_should_convert": "Eases packing decisions by grouping pre-matched pieces (1 blazer, 2 shirts, 1 trouser)."},
                {"product_name": "Architectural Tapered Trousers", "measured_post_signal": "Co-featured in Sample #4 & #5 (not isolated)", "target_save_rate": "Set after 2–3 baseline posts", "aov_tier": "Medium (₹3,295 – ₹4,995)", "funnel_role": "Outfit Pair / Add-On", "why_it_should_convert": "Increases outfit attachment when styled alongside blazers and loafers."},
                {"product_name": "Long-Staple Cotton Dress Shirts", "measured_post_signal": "1.70% save / 8.87% Est. Interaction (Sample #2 Reel)", "target_save_rate": "Set after 2–3 baseline posts", "aov_tier": "Medium (₹2,995 – ₹3,995)", "funnel_role": "Core Workwear Foundation", "why_it_should_convert": "Appeals to daily office buyers wanting breathable natural-fiber comfort."},
                {"product_name": "Fine-Gauge Silk-Merino Knitwear", "measured_post_signal": "Co-featured in Sample #1 & #4 (not isolated)", "target_save_rate": "Set after 2–3 baseline posts", "aov_tier": "Medium (₹3,495 – ₹5,495)", "funnel_role": "Transitional Layering Piece", "why_it_should_convert": "Fits smoothly under lightweight blazers for cooler evenings and AC offices."},
            ],
            "lagging_products": [
                {"product_name": "Printed Graphic Casual T-Shirts", "underperformance_pct": "Untested (0 posts in 8-item sample)", "friction_point": "Hypothesis: May sit further from quiet luxury tailoring positioning.", "strategic_action": "Untested / low priority: Run 1–2 styled Reels or Carousels first to collect real save & interaction data before deciding."},
                {"product_name": "Basic Solid Loungewear & Essentials", "underperformance_pct": "Untested (0 posts in 8-item sample)", "friction_point": "Hypothesis: Basics often generate fewer organic bookmarks than outerwear.", "strategic_action": "Untested / low priority: Test 1–2 comfort/travel Reels before confining to checkout upsells."},
            ],
            "full_catalog_apparel": [
                {
                    "category": "Linen Shirts",
                    "price_range": "₹3,495 – ₹4,495",
                    "hero_sku": "European Flax Micro-Collar Shirt in Oatmeal (₹4,295)",
                    "product_url": "https://thehouseofrare.com/collections/linen-shirts",
                    "colors": "Oatmeal, Ecru, Navy, Olive",
                    "sizes": "38 (S) – 44 (XXL)",
                    "fiber_and_origin": "100% European Flax Linen (Origin: Verify mill cert.)",
                    "care_instructions": "Cold gentle wash, steam damp, line dry in shade",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Cotton Dress Shirts",
                    "price_range": "₹2,995 – ₹3,995",
                    "hero_sku": "Long-Staple Cotton Dress Shirt (₹3,695)",
                    "product_url": "https://thehouseofrare.com/collections/shirts",
                    "colors": "Crisp White, Sky Blue, Ivory",
                    "sizes": "38 (S) – 44 (XXL)",
                    "fiber_and_origin": "100% Long-Staple Cotton (Verify mill certificate)",
                    "care_instructions": "Cold wash inside out, medium steam iron",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Tailored Blazers",
                    "price_range": "₹7,995 – ₹11,995",
                    "hero_sku": "Unstructured Linen-Wool Blazer in Navy (₹7,995)",
                    "product_url": "https://thehouseofrare.com/collections/blazers",
                    "colors": "Midnight Navy, Charcoal, Taupe",
                    "sizes": "38 – 44",
                    "fiber_and_origin": "Linen-Wool Blend (verify exact % split & mill cert on product page)",
                    "care_instructions": "Dry clean only; cedar hanger storage",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Trousers & Chinos",
                    "price_range": "₹3,295 – ₹4,995",
                    "hero_sku": "Architectural Pleated Tapered Chino (₹3,995)",
                    "product_url": "https://thehouseofrare.com/collections/trousers",
                    "colors": "Slate, Taupe, Sand, Charcoal",
                    "sizes": "30 – 36",
                    "fiber_and_origin": "98% High-Twist Compact Cotton / 2% Elastane (Confirm tolerance)",
                    "care_instructions": "Gentle cold wash, hang dry, light steam",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Knitwear & Polos",
                    "price_range": "₹3,495 – ₹5,495",
                    "hero_sku": "Fine-Gauge Brushed Silk-Blend Polo (₹3,995)",
                    "product_url": "https://thehouseofrare.com/collections/polos-knitwear",
                    "colors": "Ecru, Espresso, Charcoal",
                    "sizes": "S – XXL",
                    "fiber_and_origin": "70% Mercerized Cotton / 20% Silk / 10% Merino (0% polyester — confirm label)",
                    "care_instructions": "Cold hand wash, dry flat to keep knit shape",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Overshirts (Knit & Wool-Blend)",
                    "price_range": "₹4,995 – ₹7,995",
                    "hero_sku": "Double-Weave Wool-Blend & Knitted Overshirts (₹5,995)",
                    "product_url": "https://thehouseofrare.com/collections/overshirts",
                    "colors": "Oatmeal, Charcoal, Olive",
                    "sizes": "S – XXL",
                    "fiber_and_origin": "Verify single composition on live product page (wool-blend vs 100% cotton knit; confirm zero synthetic)",
                    "care_instructions": "Dry clean wool-blend; cold dry flat for cotton knit",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Jackets & Outerwear",
                    "price_range": "₹7,495 – ₹12,995",
                    "hero_sku": "Lightweight Matte Suede / Waxed Cotton Jacket (₹8,995)",
                    "product_url": "https://thehouseofrare.com/collections/jackets",
                    "colors": "Tobacco Suede, Midnight Navy",
                    "sizes": "S – XXL",
                    "fiber_and_origin": "100% Goat Suede or Waxed Long-Staple Cotton (Verify tannery/mill)",
                    "care_instructions": "Specialist leather/suede clean only",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Footwear",
                    "price_range": "₹5,995 – ₹8,995",
                    "hero_sku": "Handcrafted Leather Penny Loafer (₹6,995)",
                    "product_url": "https://thehouseofrare.com/collections/footwear",
                    "colors": "Chestnut Brown, Espresso Black",
                    "sizes": "UK 7 – UK 11",
                    "fiber_and_origin": "100% Full-Grain Calf Leather (Confirm craftsmanship claim)",
                    "care_instructions": "Wipe with damp cloth, apply neutral cream + shoe trees",
                    "stock_status": "Live Shopify check required",
                    "price_verified_date": "2026-12-02 (Verify before publish)",
                },
                {
                    "category": "Accessories",
                    "price_range": "₹1,995 – ₹3,495",
                    "hero_sku": "Full-Grain Leather Belt & Silk-Linen Pocket Square (₹2,495)",
                    "product_url": "https://thehouseofrare.com/collections/accessories",
                    "colors": "Espresso, Cognac, Ivory/Navy",
                    "sizes": "32 – 38 / One Size",
                    "fiber_and_origin": "100% Full-Grain Leather / 100% Natural Silk-Linen (Verify tannery & mill cert.)",
                    "care_instructions": "Store flat away from moisture",
                    "stock_status": "No live Shopify sync (Verify URL & stock before post)",
                    "price_verified_date": "Unverified Template (Verify in Shopify)",
                },
            ],
            "brand_services": [
                "150+ Physical Stores nationwide (verify active city count incl. Mumbai, Delhi-NCR, Bengaluru, Hyderabad, Pune, Chennai, Kolkata)",
                "Complimentary minor alterations in-store (verify eligible stores & turnaround SLA)",
                "WhatsApp styling help & size guidance (verify response SLA)",
                "7-day doorstep size exchanges with reverse pickup (verify courier SLA)",
            ],
            "claims_and_services_register": [
                {"claim": "150+ physical stores across India (incl. Chennai & Kolkata)", "status": "Needs Verification", "owner_to_confirm": "Retail Operations Lead", "last_checked": "To Confirm (2026-12-02)"},
                {"claim": "Complimentary in-store alterations (hem, sleeve, waist)", "status": "Needs Verification", "owner_to_confirm": "Store Operations Manager", "last_checked": "To Confirm (2026-12-02)"},
                {"claim": "WhatsApp VIP styling concierge & size consultation", "status": "Needs Verification", "owner_to_confirm": "CRM / Support Lead", "last_checked": "To Confirm (2026-12-02)"},
                {"claim": "7-day doorstep size exchange with reverse pickup", "status": "Needs Verification", "owner_to_confirm": "E-Commerce Fulfillment Lead", "last_checked": "To Confirm (2026-12-02)"},
                {"claim": "100% European flax linen & long-staple cotton mills", "status": "Needs Verification", "owner_to_confirm": "Merchandising & Sourcing QA", "last_checked": "To Confirm (2026-12-02)"},
                {"claim": "Italian-milled wool/linen blends & handcrafted loafers", "status": "Needs Verification", "owner_to_confirm": "Merchandising & Footwear QA", "last_checked": "To Confirm (2026-12-02)"},
            ],
            "off_limits_items": [
                "Polyester, acrylic, nylon, or rayon blends in core tailoring (verify 100% natural fiber split before publishing)",
                "Loud chest monogram logos or oversized branding",
                "Unapproved flash-sale shouting ('FLAT 50% OFF'); End-of-Season Sale (EOSS) & Republic Day offers require Brand Manager + Merchandising Lead approval & clean typography",
                "Naming competitors or put-downs (banned: 'mass-market cotton', 'fast fashion')",
                "Unproven claims ('wrinkle-free', 'breathes 3x faster') or fake stock urgency ('Only 2 left!') without live inventory sync",
                "Posting real customers, founders, or testimonials without signed written consent, and always label creator collabs as Paid Partnership",
            ],
            "merchandising_strategy": [
                "Feature the Unstructured Blazer (₹7,995) layered over hero shirts in top-of-funnel Reels (track UTMs per post to verify order lift).",
                "Cross-merchandise shirts with trousers inside slide 3–4 of carousels to drive multi-item cart interest (connect Shopify UTMs to measure).",
                "Group outfits into 4-piece capsules ('4-Piece Travel Capsule') consistent across posts and landing pages.",
            ],
        }

        content_strategy = {
            "recommended_pillars": [
                {"pillar": "Fit Math & Styling Teardowns", "target_share_pct": 30, "format": "9:16 Reels & Carousels", "execution_formula": "Highlight 1 common fit mistake (shoulder seam, collar droop, hem length) and show the sharp cut fix."},
                {"pillar": "Product Drops, Restocks & Social Proof", "target_share_pct": 20, "format": "Reels, Carousels & Stories", "execution_formula": "Direct selling focus: new capsule drops, verified in-stock size restocks, and signed customer reviews."},
                {"pillar": "Capsule Wardrobe Math (4-Piece Sets)", "target_share_pct": 20, "format": "Carousels & 9:16 Reels", "execution_formula": "Best capsule post (#4 = 9.00% Est. Interaction) was a Carousel — rotate both formats showing 1 hero blazer across 4+ looks."},
                {"pillar": "Fabric & Craftsmanship Details", "target_share_pct": 15, "format": "Reels & 4:5 Carousels (No static stills)", "execution_formula": "Post #6 macro static image scored lowest (2.12% Est. Interaction) — deliver weave/button proof inside motion Reels or Carousels."},
                {"pillar": "Real Customer & Founder Profiles", "target_share_pct": 15, "format": "Reels & Carousels", "execution_formula": "Spotlight real customers, founders, or architects with verified permission and written release only (no invented names)."},
            ],
            "content_to_eliminate": [
                "Static single-image grid posts (Post #3 editorial = 2.57% Est. Interaction, Post #6 macro = 2.12% Est. Interaction — lowest estimated views in 8-item sample; convert stills into Carousels or short Reels).",
                "Broad generic hashtags (#ootd) and filler slogans ('New drop live now', 'Must-have piece') that add zero search or buyer utility.",
                "Posts missing explicit DM/shop CTA (67% of audited feed posts missed a direct conversion step in full-caption scan).",
            ],
        }

        _hero_blazer_url = "https://thehouseofrare.com/products/unstructured-navy-linen-wool-blazer"
        _hero_shirt_url = "https://thehouseofrare.com/products/european-flax-micro-collar-shirt-oatmeal"
        _reel_storyboard = [
            {
                "scene": 1,
                "timecode": "0:00 - 0:02",
                "duration_sec": 2,
                "visual_action": "Open straight on side-by-side contrast: baggy collar vs Navy blazer layered cleanly over Oatmeal shirt. No logo intro.",
                "audio_script": "Three blazer fit checks first.",
                "on_screen_text": "1 BLAZER: 3 FIT CHECKS (Top 35%)"
            },
            {
                "scene": 2,
                "timecode": "0:02 - 0:06",
                "duration_sec": 4,
                "visual_action": "Close shoulder shot: drooping sleeve seam vs tailored blazer seam resting square on the shoulder bone.",
                "audio_script": "Check one: shoulder seams sit square.",
                "on_screen_text": "1. SHOULDER SEAM ON THE BONE"
            },
            {
                "scene": 3,
                "timecode": "0:06 - 0:11",
                "duration_sec": 5,
                "visual_action": "Collar detail in window light: fused micro-collar standing upright beneath the Navy blazer lapel.",
                "audio_script": "Check two: structured collars stay upright under navy lapels.",
                "on_screen_text": "2. COLLAR STANDS UPRIGHT"
            },
            {
                "scene": 4,
                "timecode": "0:11 - 0:17",
                "duration_sec": 6,
                "visual_action": "Mid-hip drape + standing-to-sitting check (Next Booked Shoot): model stands in full blazer profile (clean mid-hip hem, smooth button closure), sits 5 seconds, stands back up showing honest natural drape.",
                "audio_script": "Check three: clean mid-hip drape, sit five seconds, light creases relax.",
                "on_screen_text": "3. MID-HIP DRAPE & SIT TEST"
            },
            {
                "scene": 5,
                "timecode": "0:17 - 0:23",
                "duration_sec": 6,
                "visual_action": "Hold chest & shoulder measurement graphic pulled from the product-page Size Chart over daylight full-body frame.",
                "audio_script": "Match your chest and shoulder width against the size chart on our product page.",
                "on_screen_text": "MATCH PRODUCT-PAGE SIZE CHART"
            },
            {
                "scene": 6,
                "timecode": "0:23 - 0:30",
                "duration_sec": 7,
                "visual_action": "Hold checklist card over full Navy Blazer (₹7,995) + Oatmeal Shirt (₹4,295) look.",
                "audio_script": "Save this check and comment RARELINEN for direct product links and size chart.",
                "on_screen_text": "SAVE THIS + COMMENT 'RARELINEN'"
            },
        ]
        _total_words = sum(len(s["audio_script"].split()) for s in _reel_storyboard)
        _total_sec = sum(s["duration_sec"] for s in _reel_storyboard)
        _wps = round(_total_words / max(1, _total_sec), 2)
        _over_paced = [s["scene"] for s in _reel_storyboard if (len(re.findall(r"[A-Za-z0-9'’-]+", s["audio_script"])) / max(1, s["duration_sec"])) > 2.8]

        next_post_anatomy = {
            "format": "Next Open Morning Slot: Zero-Shoot 5-Slide Carousel (4:5) | Once 60h Shoot Booked: 30s Reel (9:16)",
            "aspect_ratio": "1080 x 1350 px (Carousel) | 1080 x 1920 px (Creator Shoot Reel)",
            "hook_duration": "Slide 1 / 0:00–0:02: Clear fit-check headline & blazer-over-shirt contrast — no logo screen",
            "pacing": f"Shoot Reel script: {_total_words} spoken words / {_total_sec}s = {_wps} words/sec (<= 2.8 words/sec limit)",
            "audio_strategy": "Zero-Shoot Carousel: Silent readable slides | Shoot Reel: Original voiceover + IG Business Royalty-Free Audio",
            "on_screen_text": "Top 35% headline safe zone; legible fit callouts above bottom 20%",
            "color_aesthetic": "Existing studio product stills for Carousel; open shade or soft window light once 60h shoot confirms",
            "thumbnail_cover": "Navy Blazer over Oatmeal Shirt PDP still: '1 BLAZER: 3 FIT CHECKS BEFORE YOU BUY'",
            "cta_architecture": "IG Shopping Product Tags + single keyword: \"Comment 'RARELINEN' for direct product links & size chart\"",
        }

        pattern_intel = {
            "capacity_note": "Capacity check: Account averages ~3 posts/wk. Running 4 weekly series simultaneously would exceed team cadence — rotate 2 active series per week (picking 1 episode per post).",
            "algorithmic_winning_patterns": [
                {
                    "pattern_name": "Side-by-side fit hook (first 1–2s)",
                    "source_label": "Industry assumption",
                    "retention_metric": "55–65% 3-sec hold range (Industry assumption)",
                    "algorithmic_mechanic": "Opening directly on a slouchy vs tailored fit contrast stops viewers in the first 1–2 seconds without any brand logo intro.",
                },
                {
                    "pattern_name": "Bookmarkable styling checklist",
                    "source_label": "From your posts",
                    "retention_metric": "Up to 3.3% saves in sample vs 2.02% avg (From your posts)",
                    "algorithmic_mechanic": "Numbered fit & layering rules make viewers save the post before buying — raising your weakest metric (2.02% save rate).",
                },
                {
                    "pattern_name": "Outdoor natural-light movement",
                    "source_label": "From your posts",
                    "retention_metric": "Higher completion than static stills (From your posts)",
                    "algorithmic_mechanic": "Walking and sitting in open shade shows how the blazer and shirt actually drape in real life.",
                },
            ],
            "retention_failure_patterns": [
                {
                    "failure_name": "Missing keyword CTA (biggest sales leak)",
                    "source_label": "From your posts",
                    "drop_off_metric": "67% of audited feed captions lacked a conversion prompt (full-caption scan)",
                    "remediation": "End every post with IG Product Tags + a post-specific keyword (e.g. 'RARELINEN' on Fri, Dec 4) wired to direct /products/ DM links.",
                },
                {
                    "failure_name": "Single static product photo",
                    "source_label": "From your posts",
                    "drop_off_metric": "Lowest % Interacted in sample (2.1%–2.6%) & lowest estimated views (From your posts)",
                    "remediation": "Use a multi-slide Carousel or short Reel instead of a flat standalone photo.",
                },
                {
                    "failure_name": "Logo intro splash screen",
                    "source_label": "Industry assumption",
                    "drop_off_metric": "High early swipe-away risk in opening 2s (Industry assumption)",
                    "remediation": "Start straight on the outfit contrast or fit problem — skip animated logo intros.",
                },
            ],
        }

        working_ips = [
            {"ip_title": "The 3-Minute Fit Fix (Immediate Day 1 Series)", "source_label": "From your posts", "series_premise": "Show 3 clear fit checks (shoulder seam, collar structure, verified size chart) on every tailoring piece.", "target_er_pct": "Sample clue only (not a forecast)", "recommended_cadence": "Next Open Morning Slot (Fri, Dec 4 at 07:30 AM IST — rolled from Dec 3)", "first_episode_concept": "Rolled Day 1 Carousel (Fri, Dec 4 at 07:30 AM IST): 1 Navy Blazer (₹7,995) — 3 Fit Checks Before You Buy (Shoulder, Collar & Size Guide)."},
            {"ip_title": "The 72-Hour Travel Capsule", "source_label": "From your posts", "series_premise": "Show 5 winter & travel pieces packing into one cabin bag for 8 boardroom-to-dinner looks.", "target_er_pct": "1-post sample clue (not a forecast)", "recommended_cadence": "Sundays (07:30 PM IST test slot)", "first_episode_concept": "Sun, Dec 6 Carousel: 5-piece cabin capsule for 8 winter travel & cocktail outfits."},
            {"ip_title": "Under The Macro Lens", "source_label": "From your posts", "series_premise": "Open-shade close-up of weave texture, mother-of-pearl buttons, collar interlining & cold-wash care.", "target_er_pct": "1-post sample clue (not a forecast)", "recommended_cadence": "Mondays or Saturdays once booked (Mon, Dec 7+ open slot)", "first_episode_concept": "Next Shoot Reel (Mon, Dec 7+ once 60h shoot confirms — avoids Sun Dec 6 Capsule slot): Open-shade oatmeal linen weave + honest 5s sit & stand check."},
            {"ip_title": "Real Men of Rare", "source_label": "Industry assumption", "series_premise": "Profiles of verified customers in their daily uniform (strictly gated on written consent).", "target_er_pct": "Industry assumption (not a forecast)", "recommended_cadence": "Bi-weekly Tuesdays (Blocked until consent)", "first_episode_concept": "Awaiting confirmed customer story & written release before opening Queue button."},
        ]

        market_trends = [
            {"trend_title": "Quiet Contemporary Tailoring (Hypothesis)", "consumer_behavior": "Hypothesis (unverified): Indian urban buyers increasingly choose clean unbranded silhouettes and breathable natural weaves over loud chest logos.", "growth_opportunity": "Show close-up collar interlining and clean shoulder construction without attacking competitors."},
            {"trend_title": "Cost-Per-Wear Thinking (Hypothesis)", "consumer_behavior": "Hypothesis (unverified): Buyers weigh ₹4,295–₹7,995 spend by counting how many settings (workday, cocktail evening, travel) one piece covers.", "growth_opportunity": "Demonstrate multi-occasion styling (shirt solo vs layered under Navy blazer) in Reels & Carousels."},
            {"trend_title": "Direct Message (DM) Shopping", "consumer_behavior": "Comment-to-DM replies deliver direct product links and size-chart guidance inside chat without forcing viewers back to the bio link.", "growth_opportunity": "Assign one distinctive keyword per post (e.g. 'RARELINEN' for Fri, Dec 4) wired to direct /products/ links + official Shopify size chart."},
        ]

        _bench_peers = [f"@{c['handle']}" for c in ((metrics_summary or {}).get("competitor_benchmark", {}).get("competitors") or [])]
        if _bench_peers:
            _has_budget = any(x in ",".join(_bench_peers).lower() for x in ("souled", "bewakoof"))
            _comp_landscape = (
                f"Benchmarked peer set in this report: {', '.join(_bench_peers)}. "
                + (
                    "Note: Custom handles from your input field replaced the default menswear cohort — leave Competitors blank to use @snitch.co.in, @vanheusenind, @allensollyindia, @jackjonesindia, @marksandspencerindia."
                    if _has_budget
                    else "Indian smart-casual & menswear peer set (connect live Business Discovery API to verify follower counts & rates)."
                )
            )
        else:
            _comp_landscape = "Indian smart-casual & menswear peer set: @snitch.co.in, @vanheusenind, @allensollyindia, @jackjonesindia, @marksandspencerindia."

        brand_positioning = {
            "current_perception": "Contemporary menswear known for clean tailoring aesthetics, retail presence, and natural-fiber shirts/blazers.",
            "competitor_landscape": _comp_landscape,
            "brand_white_space": "Accessible Contemporary Quiet Luxury: ready-to-wear architectural cuts in natural fibers priced ₹2,995–₹11,995 (confirm store services & mill certs in register).",
            "monopoly_wedge": "Measurable Objective: First capture verified baselines in Meta Insights & Shopify GA4, then grow tracked IG link clicks, 'RARELINEN' DM conversations, and attributed Shopify orders per month by Q1 2027.",
        }

        icp_profile = {
            "persona_name": "Composite Persona: Arjun, 31 (Illustrative composite — not a real customer)",
            "roles": [
                "Product / Business Lead",
                "Founder",
                "Consultant",
                "Architect / Creative Lead",
            ],
            "demographics": "Provisional target band: Men 25–42 across Mumbai, Delhi-NCR, Bengaluru, Hyderabad, Pune, Chennai & Kolkata (confirm age, gender/gift-buyer split & top cities in Instagram Insights & POS sales data)",
            "income_level": "₹22L – ₹65L+ Annual Household Income (Unverified Hypothesis — validate against CRM & AOV)",
            "psychographics": [
                "Prefers understated tailoring over loud chest branding",
                "Prioritizes breathable natural fibers over synthetic polyester",
                "Needs clear slim vs athletic sizing before ordering online",
            ],
            "buying_triggers": [
                "Board presentations & client offsites",
                "Nov–mid-Dec wedding & cocktail evenings (resuming mid-Jan)",
                "Executive travel & EOSS / Republic Day capsule refreshes",
            ],
            "core_objections": [
                "Sizing fit across different body builds -> Proof Post: Show two real model sizes with actual chest measurements (when shooting Reels) + product-page size chart in DM",
                "Linen creasing during workdays & transit -> Proof Post: Honest standing-to-sitting crease & recovery Reel (never claim 'wrinkle-free')",
                "Shape retention & dry-cleaning maintenance -> Proof Post: Cold-wash, steam & hang-dry care guide Carousel",
            ],
        }

        stp_framework = {
            "segmentation": [
                {"segment": "Occasion 1: Workday & Boardroom", "profile": "Office presentations & long client days (Age 25–42 est.)", "wardrobe_need": "Cotton dress shirts (₹2,995–₹3,995), unstructured blazers (₹7,995+), pleated chinos (₹3,295+) — Format: 9:16 Fit-Fix Reels."},
                {"segment": "Occasion 2: Wedding, Cocktail & Evening", "profile": "Nov–mid-Dec 2026 & Jan–Feb wedding/cocktail guests", "wardrobe_need": "Navy blazer (₹7,995), silk-merino polo (₹3,995), leather loafers (₹6,995), suede jacket — Format: 4:5 Layering Carousels & Evening Reels."},
                {"segment": "Occasion 3: Executive Travel & Transit", "profile": "Multi-city work trips & light cabin packing", "wardrobe_need": "4-piece travel capsule, wool-blend/knitted overshirts (₹4,995–₹7,995) — Format: 5-Slide Packing Carousels."},
                {"segment": "Occasion 4: Smart Casual & Weekend", "profile": "Daytime brunches & relaxed city weekends", "wardrobe_need": "Oatmeal micro-collar linen shirt (₹4,295), knit polos, leather belt & pocket square — Format: Open-Shade Reels & Story Polls."},
            ],
            "targeting": "Gift & partner buyers are excluded from ad/copy defaults until Instagram Insights verifies gender split.",
            "targeting_summary": "Occasion-Led Core Buyers (4 Occasions)",
            "positioning_statement": f"For men dressing across workdays, travel, and evening occasions without stiff suiting, {b_name} offers ready-to-wear natural-fiber tailoring online and in stores across India.",
            "events_calendar": [
                {"event": "Late-2026 Wedding & Cocktail Peak", "dates": "Dec 3 – Dec 13, 2026 (prior to Dec 16 – Jan 14 Kharmas pause)", "buying_trigger": "Cocktail nights, sangeet receptions & winter destination weddings", "content_angle": "Silk-merino polo + Navy Unstructured Blazer + Leather Loafer evening capsule", "approval_required": "Social Coordinator (using pre-verified SKUs/prices)"},
                {"event": "End-of-Season Sale (EOSS)", "dates": "Late Dec 2026 – Mid-Jan 2027 (TBC)", "buying_trigger": "Selective wardrobe additions on core sizes", "content_angle": "Editorial typography only (no flashy discount shouting)", "approval_required": "Brand Manager + Merchandising Lead sign-off required"},
                {"event": "Wedding Resumption & Republic Day Weekend", "dates": "Jan 15 – Jan 26, 2027", "buying_trigger": "Long-weekend travel & Q1 weddings", "content_angle": "4-Piece Capsule & Evening Tailoring Reels", "approval_required": "Merchandising Lead confirms live stock & prices"},
            ],
        }

        desire_elements = [
            {"requirement_tier": "Every Post (Required)", "element": "Verified ₹ Price, SKU Link & Owner", "why_buyers_demand_it": "Prevents stale prices or guessed product URLs before clicks or DMs.", "execution_spec": "Social Coordinator confirms live ₹ price & product URL before scheduling; put ₹ price + item name on caption line 2."},
            {"requirement_tier": "Every Post (Required)", "element": "Publish-Time Stock Re-Check & Distinct Keyword", "why_buyers_demand_it": "Prevents promoting overnight stock-outs on rolled slots and isolates DM conversions per post.", "execution_spec": "Re-verify live sizes & prices 15–30 min before publish (especially when rolled to Fri, Dec 4); tag IG Shopping products + use one post-specific keyword ('RARELINEN' for Fri, Dec 4, separate from bio 'RAREGUIDE')."},
            {"requirement_tier": "Format-Specific (Zero-Shoot Carousels)", "element": "Product-Page Chest & Shoulder Sizing Reference", "why_buyers_demand_it": "Gives shoppers real garment measurements without inventing unverified height-to-size guesses.", "execution_spec": "Point buyers to the exact chest & shoulder size chart on the product page via caption and DM (compatible with single-still zero-shoot carousels)."},
            {"requirement_tier": "Format-Specific (Creator Shoot Reels)", "element": "Optional Representative Height Models + Real Chest Sizes", "why_buyers_demand_it": "Addresses slim vs athletic fit objections when live creator shoots are booked.", "execution_spec": "When shooting video models, pair an average build (e.g. 5'8\") with a taller build (e.g. 6'1\") stating actual garment chest sizes rather than height formulas."},
            {"requirement_tier": "Format-Specific (Reels & Carousels)", "element": "Open-Shade / Studio Detail + Wash/Steam Care", "why_buyers_demand_it": "Shows weave texture, button stitching, and answers care/shrinkage questions without blowout.", "execution_spec": "Use crisp studio close-ups (Carousels) or open-shade daylight (Reels 08:30–10:30 AM IST) + cold-wash/steam care notes."},
            {"requirement_tier": "Format-Specific (Creator Shoot Reels)", "element": "Standing-to-Sitting Crease & Drape Test", "why_buyers_demand_it": "Answers real linen creasing and travel recovery questions honestly.", "execution_spec": "Model walks forward, sits for 5 seconds, and stands back up showing natural drape (Mon, Dec 7+ once 60h shoot confirms — clear of Sun, Dec 6 Capsule; never claim 'wrinkle-free')."},
        ]

        brand_voice = {
            "tone_words": ["Calm", "Tailored", "Matter-of-fact", "Zero hype"],
            "language_policy": "Clean English only (avoid forced Hinglish slang unless part of an approved campaign).",
            "emoji_rule": "Maximum 1–2 functional emojis per caption (e.g., 📍 or 🔗); never exclamation streaks or hype emojis (🔥🚀💯).",
            "good_caption_example": "Linen that holds its collar.\nEuropean Flax Micro-Collar Shirt in Oatmeal — ₹4,295 (verify live price & fabric cert).\n[Model Sizing Placeholder — insert actual model height & chest or link product-page size chart].\nComment 'RARELINEN' for direct product links & size guide.",
            "bad_caption_example": "OMG!! NEW DROP LIVE NOW 🔥🔥 Must-have piece at insane quality — better than mass-market cotton!! Grab yours before it's gone forever!! #ootd #mensfashion",
        }

        conversion_baselines = [
            {"metric": "Monthly Tracked IG Link Clicks", "current_baseline": "To Confirm (Connect GA4 + Bio/DM UTMs)", "target_q1_2027": "Capture first 2–3 post baseline, then set target"},
            {"metric": "DM-to-Order Conversion Rate", "current_baseline": "To Confirm (Connect Automated DM + Checkout Tracking)", "target_q1_2027": "Capture first 2–3 post baseline, then set target"},
            {"metric": "IG-Attributed Store Visits", "current_baseline": "To Confirm (Connect POS store code / UTM)", "target_q1_2027": "Target TBC with Retail Ops after baseline"},
        ]

        agent_approval_rules = {
            "autonomous_allowed": [
                "Draft Tier A (Zero-Shoot) 5-slide carousels using verified product URLs, catalog prices, and visual fit callouts",
                "Auto-reply to post-specific triggers (e.g. 'RARELINEN' or bio 'RAREGUIDE') with UTM product links & product-page size chart",
                "Apply clean hashtags (3–5 specific tags) and descriptive alt text",
            ],
            "human_approval_required": [
                "Any Tier B creator shoot Reel (model booking, location lighting, final edit approval)",
                "Any price update, EOSS discount, or Republic Day offer (requires Merchandising Lead + Brand Manager sign-off)",
                "Any unverified fabric/mill origin or service claim ('150+ stores', 'European flax', 'Italian wool' until confirmed in Claims Register)",
                "Publishing real customers, founders, influencers, or testimonials (requires signed consent + Paid Partnership disclosure)",
            ],
        }

        _caption_draft = (
            "Save these 3 visual blazer fit checks before ordering online.\n"
            "Unstructured Blazer in Navy (₹7,995) layered over Micro-Collar Shirt in Oatmeal (₹4,295).\n\n"
            "3 visual checks you can inspect directly from our studio photos:\n"
            "1. Shoulder seam sits squarely on the shoulder bone (no droop).\n"
            "2. Shirt collar stays upright under the blazer lapels.\n"
            "3. Clean mid-hip jacket drape with zero pulling at the middle button.\n\n"
            "Before ordering, match your flat chest & shoulder width to the size chart on the product page.\n"
            "[Optional teaser — include ONLY if the follow-up shoot books within 10 days: Live 5s sit & crease-recovery video coming soon.]\n\n"
            "Tap the Instagram Product Tags or comment 'RARELINEN' for direct blazer & shirt links + sizing guide.\n\n"
            "#rarerabbit #unstructuredblazer #menswearindia #tailoringguide"
        )
        _unverified_claims_used = [
            c["claim"] for c in product_intel.get("claims_and_services_register", [])
            if ("150+" in c["claim"] and "150+" in _caption_draft) or ("European flax" in c["claim"] and "European flax" in _caption_draft)
        ]
        _direct_url_ok = all("/products/" in u for u in (_hero_blazer_url, _hero_shirt_url))
        _pre_flight_gates = [
            {
                "gate": "1. Tier B Script Pacing (Static Word Check)",
                "status": "PASS (Static Word Count)" if (not _over_paced and _wps <= 2.8) else "BLOCKED",
                "detail": f"Sit-test Reel script: {_total_words} spoken words / {_total_sec}s = {_wps} words/sec (<= 2.8 words/sec target; zero rushed scenes).",
            },
            {
                "gate": "2. Production Lead Time & Teaser Expiry",
                "status": "READY FOR FRI DEC 4 (07:30 AM IST) | HOLD SHOOT REEL",
                "detail": "Zero-shoot Carousel rolls to next open 7:30 AM IST slot (Fri, Dec 4 since Dec 3 7:30 AM already passed — never auto-publish mid-morning). Drop the optional 'coming soon' caption/slide line unless the follow-up shoot books within 10 days; Shoot Reel moves to Mon, Dec 7+ to stay clear of Sun, Dec 6 Capsule.",
            },
            {
                "gate": "3. Product URLs & Publish-Time Re-Check",
                "status": "RE-VERIFY AT PUBLISH TIME (No Live Store Sync)",
                "detail": f"URLs use product template slugs ({_hero_blazer_url.split('/')[-1]}, {_hero_shirt_url.split('/')[-1]}). Because approving on Dec 3 rolls publish to Fri, Dec 4 (07:30 AM IST), re-verify HTTP 200 URLs, fabric wording, live prices & in-stock sizes 15–30 min before the Dec 4 publish window — never rely on prior-day checks.",
            },
            {
                "gate": "4. Fabric, Lining & Store Claims",
                "status": "NEEDS VERIFICATION (Pending Claims Register)" if not _unverified_claims_used else "BLOCKED",
                "detail": "Copy removes unverified '150+ stores', 'wrinkle-free', and 'unlined' claims, but exact fabric % splits, mill certificates, and care specs remain unverified until confirmed on the live store.",
            },
            {
                "gate": "5. Business Audio Licensing (Shoot Reel)",
                "status": "PASS (Static Rule Locked)",
                "detail": "Zero-shoot Carousel is silent; Shoot Reel locks original voiceover + Instagram Business Royalty-Free Sound Collection (no restricted commercial music).",
            },
        ]

        next_post_plan = {
            "selected_episode": "The 3-Minute Fit Fix — Zero-Shoot Carousel (Follow-up Shoot Reel Mon, Dec 7+ Once Booked)",
            "title": "1 Navy Blazer: 3 Fit Checks Before You Buy",
            "owner_card": {
                "post_this": "Rolled to Fri, Dec 4 at 07:30 AM IST (Dec 3 morning slot passed): 5-slide Zero-Shoot Carousel ('1 Navy Blazer: 3 Fit Checks Before You Buy') showing 3 visual checks from existing studio photos + 'RARELINEN' DM (UTM: day1_dec4_rarelinen). Keep the bracketed 'coming soon' caption line ONLY if shoot books within 10 days.",
                "why": "Educational styling & fit carousels lead saves in the sample (3.09%–3.29% vs 2.02% avg), and 4 of 6 sample posts miss a clear shopping CTA.",
                "expected_result": "Capture your first real 48h baseline: log total saves, 'RARELINEN' DMs, product-link clicks, cart adds, and completed orders (numeric thresholds will be set after 2–3 real posts).",
                "what_we_need_from_you": "1) Verify exact live product URLs & single fabric wording (e.g. Linen-Wool), 2) Confirm studio front/shoulder/collar photos for Slides 1–4, 3) Approve now -> re-verify ₹7,995 / ₹4,295 pricing & in-stock sizes 15–30 min before Fri Dec 4 07:30 AM IST publish; delete optional 'coming soon' teaser unless shoot books within 10 days.",
            },
            "product_tags": "Tag Unstructured Linen-Wool Blazer in Navy (₹7,995) and Micro-Collar Shirt in Oatmeal (₹4,295) via Instagram Shopping Product Tags on Slide 1 & Slide 5 (confirm live product links before Dec 4 publish).",
            "goal_metric": "Baseline capture (0 prior tracked posts): log 48h saves, 'RARELINEN' DMs, link clicks, cart adds & completed orders before locking targets after 2–3 real posts.",
            "why_this_post": "4 of 6 feed posts miss a clear CTA, Save Rate (2.02%) is your top intent clue vs 3.29% sample best, and educational Carousels perform without waiting on a shoot.",
            "target_segment": "Occasion 1 & 2: Workday & Early-December Cocktail Guests (Men 25–42 est.)",
            "product_featured": "Unstructured Linen-Wool Blazer in Navy (₹7,995) + Micro-Collar Shirt in Oatmeal (₹4,295)",
            "target_customer_occasion": "Men shopping smart-casual blazers & shirts online who worry about shoulder droop, collar sag, or mid-hip drape/closure fit.",
            "format": "Zero-Shoot 5-Slide Carousel (Rolled to Fri, Dec 4 at 07:30 AM IST) | Follow-Up 30s Shoot Reel (Mon, Dec 7+ once 60h shoot confirms)",
            "pillar": "Education & Styling",
            "hook_summary": "Option 1 (Recommended): '1 Navy Blazer: 3 Fit Checks Before You Buy' | Option 2: 'Save these 3 visual blazer fit checks before ordering' | Option 3 (Shoot Reel): Collar & live sit-recovery test.",
            "proof_element": "Zero-Shoot Carousel: Existing studio stills showing (1) shoulder seam alignment, (2) upright collar stand, (3) clean mid-hip drape & button closure (plus size chart link in caption/DM; sit-test Reel follows Mon, Dec 7+ once booked).",
            "body_summary": "3 unified visual checks: 1) Shoulder seam sits square on bone, 2) Shirt collar stands upright under lapels, 3) Mid-hip drape & smooth middle-button closure (product-page size chart linked in caption & DM).",
            "visual_direction": "Carousel: Existing studio stills + clean callout arrows. Follow-Up Reel: Open shade / window light (08:30–10:30 AM IST) with live 5s sit-and-stand crease check.",
            "post_time_slot": "Fri, Dec 4 at 07:30 AM IST (rolled from Dec 3 passed morning slot — never publish mid-morning; re-verify stock/price at publish time) | Shoot Reel: Mon, Dec 7+ once 60h shoot confirms (clear of Sun, Dec 6 Capsule). Times are test assumptions until Insights connects.",
            "avoid_list": "Logo intro, single static photo, unverified '150+ stores', 'wrinkle-free' or 'unlined' claims, guessed height-to-size brackets, commercial music, expired 'coming soon' teasers (>10 days without booking), prior-day unverified stock checks, collection-page links.",
            "success_target": "No fixed target on 0 live baseline: record 48h saves (vs 2.02% sample clue), 'RARELINEN' DMs, tracked product-link clicks, cart adds & completed orders; establish thresholds after 2–3 real posts.",
            "boost_trigger": "ONLY after Meta Insights & website purchase tracking verify active and 2–3 real posts set a baseline: test ₹500–₹1,000/day for 3–5 days (₹2,500–₹5,000 cap) on top-20% 48h posts; stop below your margin break-even return floor or if frequency > 2.2.",
            "pinned_comment": "Compare flat chest & shoulder widths on our Size Guide (link via DM)! Comment 'RARELINEN' and we'll DM direct blazer & shirt links + sizing help.",
            "carousel_auto_publish_tier": {
                "tier_label": "Carousel Publish Spec — Zero-Shoot 5-Slide Carousel (Built Strictly From Existing Studio Photos)",
                "scheduled_slot": "Fri, Dec 4 at 07:30 AM IST (Re-Verify Price & Stock at Publish Time)",
                "slides": [
                    {"slide": 1, "headline": "1 Navy Blazer: 3 Visual Fit Checks Before You Buy", "visual": "Existing front studio still of Unstructured Linen-Wool Blazer (₹7,995) over Oatmeal Shirt (₹4,295) + IG Product Tags + optional subline ONLY if shoot booked within 10 days: 'live sit-test Reel coming soon'."},
                    {"slide": 2, "headline": "Check 1: Shoulder Seam Sits Square on the Bone", "visual": "Existing studio shoulder crop with clean vector arrow showing exact seam alignment vs droop (no shoot needed)."},
                    {"slide": 3, "headline": "Check 2: Shirt Collar Stays Upright Under Lapels", "visual": "Existing studio collar close-up highlighting crisp stand under the blazer lapels (zero collapse)."},
                    {"slide": 4, "headline": "Check 3: Mid-Hip Jacket Drape & Smooth Button Closure", "visual": "Existing front & side studio stills showing clean mid-hip hem length with zero pulling across the middle button + note: 'Check flat chest widths in caption/DM; sit-test teaser optional ONLY if shoot booked within 10 days.'"},
                    {"slide": 5, "headline": "Save These 3 Checks + Comment 'RARELINEN'", "visual": "3-check summary card with IG Product Tags + prompt: Comment RARELINEN for direct product links & size chart on the product page (separate from bio keyword RAREGUIDE)."},
                ],
            },
            "creator_shoot_tier_label": "Creator Shoot Spec — 30s Reel (Target Mon, Dec 7+ Once 60h Shoot Confirms — Clear of Sun Dec 6 Capsule)",
            "target_objective": "Capture first 48h baseline for Saves, 'RARELINEN' DMs, /products/ clicks & orders",
            "pacing_spec": f"{_total_words} spoken words across {_total_sec}s ({_wps} words/sec <= 2.8 limit); Navy Blazer featured from 0:00.",
            "hook_scene": "0:00–0:02: Side-by-side contrast — sagging collar vs tailored Navy Blazer (₹7,995) layered over Oatmeal Shirt (₹4,295). No logo screen.",
            "storyboard": _reel_storyboard,
            "caption_copy": _caption_draft,
            "alt_text_seo": "1 Navy Blazer 3 Visual Fit Checks carousel featuring Unstructured Navy Blazer (₹7,995) over Oatmeal Micro-Collar Shirt (₹4,295): shoulder seam alignment, upright collar stand, clean mid-hip jacket drape, and size guide on the product page.",
            "cta_keyword": "RARELINEN",
            "owner_approval_checks": [
                {"check": "Live Price & Stock Re-Check", "status": "RE-VERIFY AT PUBLISH TIME", "detail": "Re-check ₹7,995 Blazer / ₹4,295 Shirt prices & in-stock sizes 15–30 min before the rolled Fri Dec 4 (07:30 AM IST) slot."},
                {"check": "Approved Product Links & Studio Stills", "status": "CONFIRM ASSETS", "detail": "Confirm direct product-page links and existing front/shoulder/collar studio photos for Slides 1–4 (zero shoot required)."},
                {"check": "Fabric & Teaser Wording", "status": "READY (RULES LOCKED)", "detail": "No unverified '150+ stores', 'wrinkle-free' or 'unlined' claims; keep optional 'coming soon' video line ONLY if follow-up shoot books within 10 days."},
                {"check": "Publish Window", "status": "ROLLED TO FRI DEC 4 (07:30 AM IST)", "detail": "Today's morning slot already passed; approving queues for Fri Dec 4 at 07:30 AM IST (follow-up Shoot Reel held for Mon Dec 7+)."},
            ],
            "pre_flight_gates": _pre_flight_gates,
            "pre_flight_checks": [f"[{g['status']}] {g['gate']}: {g['detail']}" for g in _pre_flight_gates],
            "dm_automation_spec": {
                "trigger_word": "RARELINEN",
                "instant_response": (
                    "Here are your direct product links & official sizing guide (re-verify live URLs, prices & stock before Fri Dec 4 07:30 AM publish):\n\n"
                    f"🧥 Unstructured Navy Blazer (₹7,995): {_hero_blazer_url}?utm_source=instagram&utm_medium=dm&utm_campaign=day1_dec4_rarelinen\n"
                    f"👔 Oatmeal Micro-Collar Shirt (₹4,295): {_hero_shirt_url}?utm_source=instagram&utm_medium=dm&utm_campaign=day1_dec4_rarelinen\n"
                    "📏 How to Pick Your Size (Size Chart on the Product Page):\n"
                    "• Measure a well-fitting blazer or shirt flat across the chest and shoulder seam and match it to the Size Chart on the product pages above.\n"
                    "• Layering over knitwear? Compare sleeve and chest measurements in the Size Guide.\n"
                    "🔗 Store Locator: https://thehouseofrare.com/pages/stores (confirm active link)\n\n"
                    "Reply with your chest measurement (inches/cm) if you'd like help matching the size chart!"
                )
            },
            "story_support_plan": {
                "frame_1": "5s collar & blazer clip + Poll Sticker: 'Packing for Dec travel or cocktail evening? [Travel / Cocktail]'",
                "frame_2": f"Checklist graphic + direct Link Sticker: 'Shop Navy Blazer (₹7,995)' -> {_hero_blazer_url}?utm_campaign=day1_dec4_story",
            },
            "success_metrics_48h": {
                "baseline_rule": "No live baseline yet — log all 5 counts below over 48h; lock numeric targets after 2–3 real tracked posts.",
                "save_rate_log": "Log 48h saves / views (directional sample clue: 2.02%)",
                "dm_keyword_replies_log": "Log total DM 'RARELINEN' conversations in 48h",
                "link_clicks_log": "Log tracked /products/ link clicks in 48h",
                "cart_and_orders_log": "Log add-to-carts and completed orders attributed to UTM day1_dec4_rarelinen (and day1_dec4_story)",
            }
        }

        content_calendar = [
            {"day": "Day 1 (Rolled: Fri, Dec 4 AM)", "scheduled_time": "07:30 AM IST", "format": "Carousels", "series": "The 3-Minute Fit Fix", "pillar": "Fit & Layering", "tier": "Zero-Shoot Carousel", "hero_sku": "Navy Linen-Wool Blazer (₹7,995 #1 Cap) + Oatmeal Shirt (₹4,295)", "hook": "1 Navy Blazer: 3 Visual Fit Checks Before You Buy (Shoulder, Collar, Mid-Hip Drape).", "caption": "Save these 3 visual blazer fit checks before ordering online... [teaser optional only if shoot booked <=10d]", "cta": "IG Product Tags + Comment 'RARELINEN' (UTM: day1_dec4_rarelinen)", "goal_target": "Log 48h baseline: saves, 'RARELINEN' DMs, clicks & orders", "result_vs_target": "Approve Dec 3 -> Re-Verify Stock/Price Dec 4 7:00 AM -> Publish 7:30 AM -> Log 48h", "status": "Needs 1-Click Approval (Rolls Fri Dec 4 + Publish-Time Re-Check)", "can_schedule": True, "requires_approval": True},
            {"day": "Day 1 Evening (Fri, Dec 4 PM)", "scheduled_time": "07:30 PM IST", "format": "Stories", "series": "Stories Pulse", "pillar": "Drop & Sizing Poll", "tier": "Stories (Zero Shoot)", "hero_sku": "Fine-Gauge Silk-Blend Polo (₹3,995)", "hook": "Poll: Crisp Oatmeal shirt or Silk-Merino Polo under an evening jacket?", "caption": "Vote + tap direct /products/ link sticker (re-verify sizes pre-post).", "cta": "Poll + Link Sticker (UTM: day1_pm_dec4_story)", "goal_target": "Log 24h baseline: poll votes, Story link CTR & replies", "result_vs_target": "Pending Publish -> Re-Check Stock Dec 4 PM -> Log 24h", "status": "Ready (Zero Shoot)", "can_schedule": True, "requires_approval": False},
            {"day": "Day 3 (Sun, Dec 6)", "scheduled_time": "07:30 PM IST", "format": "Carousels", "series": "The 72-Hour Travel Capsule", "pillar": "Capsule Wardrobe", "tier": "Tier B (Needs Stills/Stock)", "hero_sku": "5-Piece Capsule (Cotton Shirt, Chino, Polo, Overshirt, Belt)", "hook": "The 5-piece executive travel capsule: 1 cabin bag, 8 boardroom-to-dinner looks.", "caption": "Matches 5-piece capsule rule across cotton shirt, chinos, knitwear, overshirt & belt.", "cta": "IG Product Tags + Comment 'RARECAPSULE' (UTM: day3_dec6)", "goal_target": "Log 48h baseline: saves, multi-SKU clicks & cart adds", "result_vs_target": "Verify 5 SKUs In-Stock -> Log 48h -> Calibrate capsule KPI", "status": "Needs Production (Stock Check)", "can_schedule": False, "requires_approval": True},
            {"day": "Day 4 (Mon, Dec 7 — Once 60h Shoot Booked)", "scheduled_time": "10:30 AM IST", "format": "Reels", "series": "Under The Macro Lens", "pillar": "Craft & Crease Proof", "tier": "Tier B (Needs 60h Shoot)", "hero_sku": "Oatmeal Micro-Collar Shirt (₹4,295)", "hook": "Open-shade weave inspection + honest 5-second sit & stand linen test.", "caption": "Real linen creases slightly and recovers cleanly in motion — shown in window light.", "cta": "IG Product Tags + Comment 'RARECRAFT' (UTM: day4_dec7_rarecraft)", "goal_target": "Log 48h baseline: 3s hold, saves, 'RARECRAFT' DMs & clicks", "result_vs_target": "Book 60h Shoot First -> Re-Check Stock Dec 7 -> Log 48h", "status": "Hold Until 60h Shoot Confirmed", "can_schedule": False, "requires_approval": True},
            {"day": "Day 5 (Tue, Dec 8)", "scheduled_time": "07:30 PM IST", "format": "Stories", "series": "Real Men of Rare", "pillar": "Customer Proof", "tier": "Stories (Consent Gate)", "hero_sku": "Verified Customer Look (SKU TBC)", "hook": "Verified buyer spotlight — held until signed customer release & photos are approved.", "caption": "Real customer fit story with signed permission and actual garment size.", "cta": "Link Sticker + DM 'RAREPROOF' (UTM: day5_dec8)", "goal_target": "Log 24h baseline: completion %, link clicks & 'RAREPROOF' replies", "result_vs_target": "Blocked on Consent -> Unlock Before Queue", "status": "Blocked (Consent Required)", "can_schedule": False, "requires_approval": True},
            {"day": "Day 7 (Thu, Dec 10)", "scheduled_time": "07:30 AM IST", "format": "Reels", "series": "The 3-Minute Fit Fix", "pillar": "Cocktail & Wedding Prep", "tier": "Tier B (Needs Shoot)", "hero_sku": "Navy Blazer (₹7,995 #2 Cap) + Silk-Merino Polo (₹3,995)", "hook": "Before the mid-December wedding pause: clean evening blazer layering check.", "caption": "Early-December cocktail styling before Dec 16 pause (final Blazer feature in 14-day cap).", "cta": "IG Product Tags + Comment 'RAREEVENING' (UTM: day7_dec10)", "goal_target": "Log 48h baseline vs first 2–3 posts: 3s hold, DMs & bundle orders", "result_vs_target": "Needs Shoot -> Log 48h -> Compare vs Post 1–3 baseline", "status": "Needs Production (Shoot Required)", "can_schedule": False, "requires_approval": True},
            {"day": "Day 8 (Fri, Dec 11)", "scheduled_time": "07:30 PM IST", "format": "Stories", "series": "Stories Pulse", "pillar": "Drop & Stock Check", "tier": "Stories (Zero Shoot)", "hero_sku": "Pleated Tapered Chino (₹3,995)", "hook": "Weekend size check: Slate & Sand pleated chinos (template — check live stock 30–36 first).", "caption": "Direct link sticker to chino product page + size chart after checking inventory.", "cta": "Tap Link Sticker (UTM: day8_dec11)", "goal_target": "Log 24h baseline: link CTR & cart adds on chino sticker", "result_vs_target": "Verify Stock Dec 11 -> Log 24h -> Compare vs Day 1 PM Story", "status": "Ready (Zero Shoot — Check Stock First)", "can_schedule": True, "requires_approval": False},
            {"day": "Day 9 (Sat, Dec 12)", "scheduled_time": "10:30 AM IST", "format": "Carousels", "series": "Under The Macro Lens", "pillar": "Craft & Care", "tier": "Tier B (Needs Assets)", "hero_sku": "Cotton Shirt + Merino-Silk Care Guide", "hook": "Cold-wash, steam & wooden-hanger storage guide for linen, cotton & merino weaves.", "caption": "Solves buyer dry-cleaning & shrinkage objections cleanly without overclaiming.", "cta": "Save Care Guide + Comment 'RARECARE' (UTM: day9_dec12)", "goal_target": "Log 48h saves & 'RARECARE' DMs (compare against initial 2–3 post baseline)", "result_vs_target": "Needs Studio Cards -> Log 48h -> Repeat / Drop", "status": "Needs Production (Creative)", "can_schedule": False, "requires_approval": True},
            {"day": "Day 10 (Sun, Dec 13)", "scheduled_time": "07:30 PM IST", "format": "Carousels", "series": "The 72-Hour Travel Capsule", "pillar": "Capsule Wardrobe", "tier": "Tier B (Needs Assets)", "hero_sku": "Matte Suede Jacket (₹8,995) + Cotton Shirt + Chino + Knit + Loafer", "hook": "Winter getaway 5-piece kit: styling Suede Jacket over cotton shirt & tapered chinos.", "caption": "Spaced 7 days after Day 3 Capsule; tests untested Suede Jacket & Leather Loafer SKUs.", "cta": "IG Product Tags + Comment 'RAREWINTER' (UTM: day10_dec13)", "goal_target": "Log 48h saves & clicks on untested Outerwear/Footwear vs Day 3 Capsule", "result_vs_target": "Verify Stock -> Log 48h -> Keep / Drop", "status": "Needs Production (Assets / Stock)", "can_schedule": False, "requires_approval": True},
            {"day": "Day 13 (Wed, Dec 16)", "scheduled_time": "07:30 AM IST", "format": "Stories", "series": "Stories Pulse", "pillar": "Accessories & Gift Prep", "tier": "Stories (Zero Shoot)", "hero_sku": "Leather Belt & Silk-Linen Pocket Square (₹2,495)", "hook": "Holiday finish: Leather belts & silk-linen squares (check live stock before posting).", "caption": "Two-frame finish driving direct clicks on accessories.", "cta": "Tap Link Sticker (UTM: day13_dec16)", "goal_target": "Log 24h link CTR & add-on cart adds; finalize Sprint 2 targets", "result_vs_target": "Pending Stock Check -> Log 24h -> Lock Sprint 2 thresholds", "status": "Ready (Zero Shoot — Check Stock First)", "can_schedule": True, "requires_approval": False},
        ]

        paid_performance = {
            "whitelisting_criteria": "Boost ONLY after Insights & website purchase tracking verify active and 2–3 real posts establish a baseline: select top-20% 48h organic posts by saves & 3s hold.",
            "daily_test_budget": "₹500 – ₹1,000 / day for 3–5 days (₹2,500–₹5,000 test cap; scale only when cost per order beats target).",
            "targeting_audiences": [
                "Broad + Similar Buyers matching past orders (verified site purchasers)",
                "90-day Instagram engagers & product-page visitors",
                "Local Store Catchment: Men 26–42 within 15km of confirmed store hubs",
            ],
            "target_roas": "Compute break-even return floor from gross margin, return rate & average order value before ads",
            "fatigue_threshold": "Stop test after 5 days, if return falls below your margin break-even floor, or if frequency passes 2.2.",
        }

    # 2. Fragrance, Perfumery & Scent D2C (e.g. @bombayperfumery, @isakfragrances, @nasoprofumi)
    elif is_frag_cat:
        top_pct = float(_top_post.get("engagement_rate_pct") or 0)
        top_type = _friendly_format_label(_top_post.get("media_type") or "CAROUSEL_ALBUM")
        top_save = float(_top_post.get("save_rate_pct") or 0)
        sec_pct = float(_second_post.get("engagement_rate_pct") or 0)
        bot_type = _friendly_format_label(_bottom_post.get("media_type") or "IMAGE")
        bot_pct = float(_bottom_post.get("engagement_rate_pct") or 0)

        hero_web = next((p for p in web_products if p.get("catalog_category") == "Perfume"), web_products[0] if web_products else None)
        trial_web = next((p for p in web_products if p.get("is_explicit_sampler")), None)
        ambiguous_set_web = next((p for p in web_products if p.get("catalog_category") == "Gift Box / Set"), None)
        detected_cats = web_cat.get("catalog_categories") or []
        detected_cats_str = ", ".join(detected_cats) if detected_cats else "Fragrance SKUs"
        is_story_led = bool(web_cat.get("is_story_led"))
        uniform_price_val = web_cat.get("uniform_price_value") or ""

        if hero_web:
            hero_sku_label = f"{hero_web['title']} — {hero_web['size_display']}, {hero_web['price']}"
            hero_url_val = hero_web["url"]
        else:
            hero_sku_label = "[Hero SKU needed: Name, ml/g & verified ₹ price]"
            hero_url_val = "[URL needed — confirm direct hero SKU link]"

        if trial_web:
            trial_sku_label = f"{trial_web['title']} — {trial_web['size_display']}, {trial_web['price']}"
            trial_url_val = trial_web["url"]
        else:
            trial_sku_label = "[Confirm if sampler / trial kit exists — if yes, add name, ml & ₹ price]"
            trial_url_val = "[URL needed if sampler kit offered]"

        verified_col_url = web_collections[0] if web_collections else f"[URL needed — confirm collection/bestseller page on {site} rather than homepage root]"
        peer_str = ", ".join(_bench_peers) if _bench_peers else "@isakfragrances, @boondfragrances, @nasoprofumi, @neeshperfumes"
        calendar_guardrails_note = (
            f"All rows stay BLOCKED until @{handle} confirms sizes/ml, remaining prices & owner-only claims • "
            f"Cadence fits ~3 feed posts/wk + supporting Stories • Bio keyword '{bio_kw}' is separate from post keyword '{post_kw}'."
        )

        size_q = (
            f"What ml/g size is {hero_web['title']}? Confirm concentration (EDP/Extrait/Attar)."
            if hero_web and not hero_web["is_real_size"]
            else "Confirm hero SKU name, concentration & bottle ml/g."
        )
        price_q = (
            f"Site lists {uniform_price_val} across multiple items — is this a full-bottle price or starting tier?"
            if uniform_price_val
            else "Confirm exact verified ₹ price & ₹/ml."
        )
        set_q = (
            f"Is {ambiguous_set_web['title']} a trial sampler kit, a multi-scent pack, or candles? State exact ml/g."
            if ambiguous_set_web
            else "State whether a discovery/sampler kit exists (skip if full bottles only)."
        )
        mix_q = (
            f"Store catalog includes {detected_cats_str}. Confirm which category leads Post #1."
            if len(detected_cats) > 1
            else "Confirm hero SKU URL is live & in stock."
        )

        owner_intake_form = [
            {"field": "1. Hero SKU & Size (ml/g)", "status": "Needs Size" if (hero_web and not hero_web["is_real_size"]) else ("Pre-filled (Verify)" if hero_web else "Needs Input"), "value": hero_sku_label, "owner_check": size_q},
            {"field": "2. Price Check (₹)", "status": "Verify Base Tier" if uniform_price_val else ("Pre-filled (Verify)" if hero_web else "Needs Input"), "value": hero_web["price"] if hero_web else "[Enter verified ₹ price]", "owner_check": price_q},
            {"field": "3. Hero URL & Product Mix", "status": "Pre-filled (Verify)" if hero_web else "Needs Input", "value": hero_url_val, "owner_check": mix_q},
            {"field": "4. Set / Sampler Clarification", "status": "Pre-filled (Verify)" if trial_web else "Owner Clarification Needed", "value": f"{ambiguous_set_web['title']} ({ambiguous_set_web['price']})" if ambiguous_set_web else trial_sku_label, "owner_check": set_q},
            {"field": "5. Collection / Bio Link URL", "status": "Pre-filled (Verify)" if web_collections else "Needs Input", "value": verified_col_url, "owner_check": "Replace homepage root in IG bio"},
            {"field": "6. Top / Heart / Base Notes", "status": "Owner Sign-off Needed", "value": "[List exact Top, Heart & Base notes]", "owner_check": "Confirm notes cleanly (story copy alone does not guarantee full pyramid)"},
            {"field": "7. Wear Hours & IFRA Safety", "status": "Owner Only (Not on site)", "value": "[Real tested wear hours skin vs clothes + IFRA / allergen confirmation]", "owner_check": "Required before any longevity or safety copy"},
        ]

        keyword_intel = {
            "sample_disclaimer": (
                f"Simulated fragrance category sample ({_post_count} items — not live @{handle} posts). "
                + ("Hero SKU titles/prices below were pre-filled from live website; notes & wear-test claims remain unverified." if has_web_skus else "SKU names, bottle ml, concentration & ₹ prices remain unconfirmed placeholders until catalog input.")
            ),
            "winning_keywords": [
                {"keyword": "Top / Heart / Base notes pyramid", "avg_er_pct": f"{top_pct:.2f}% (Sample {top_type})", "save_multiplier": f"{top_save:.2f}% save rate (Sample)", "intent_level": "High Bookmark Intent", "rationale": "Solves blind-buy hesitation by translating mood descriptions into clear scent notes."},
                {"keyword": "Low-risk trial / sampler option (if offered)", "avg_er_pct": f"{sec_pct:.2f}% (Sample #2)", "save_multiplier": f"{_avg_save_pct:.2f}% avg sample saves", "intent_level": "First-Purchase Gateway", "rationale": "If a sampler or travel size exists, featuring it lowers online blind-buy friction."},
                {"keyword": "Honest wear-test hours (skin vs clothes)", "avg_er_pct": "Untested (Measure on real Reels)", "save_multiplier": "Untested (Log 48h saves)", "intent_level": "Trust & Longevity Proof", "rationale": "Replaces vague 'all-day' claims with real pulse-point check-in logs across stated hours."},
                {"keyword": "Concentration & ml / ₹-per-ml clarity", "avg_er_pct": "Untested (Baseline pending)", "save_multiplier": "Untested", "intent_level": "Value Comparison", "rationale": "Clear concentration (if EDP/Extrait/Attar) and bottle size prevent price sticker shock."},
            ],
            "losing_keywords": [
                {"keyword": "Best long-lasting perfume", "avg_er_pct": "Not in sample (Rule)", "bounce_rate_pct": "High skepticism risk", "fatigue_verdict": "Unsubstantiated Superlative", "rationale": "Flagged claim: replace 'best' or '24h beast mode' with real tested concentration & stated wear hours."},
                {"keyword": "Luxury fragrance experience", "avg_er_pct": "Not in sample (Rule)", "bounce_rate_pct": "Early scroll-away risk", "fatigue_verdict": "Vague Poetic Filler", "rationale": "Tells online buyers nothing about scent family (woody, citrus, spicy), occasion, or projection."},
                {"keyword": "New scent live now", "avg_er_pct": f"{bot_pct:.2f}% ({bot_type} clue)", "bounce_rate_pct": "Low reply signal", "fatigue_verdict": "No Buyer Utility", "rationale": "Announcements without notes, bottle size, or verified link generate few saves or DMs."},
            ],
            "copywriting_rules": [
                "Rule 1: Open captions with a real blind-buy question or verified scent notes on line 1; place [SKU Name], [ml], and verified [₹ Price] on line 2.",
                "Rule 2: Include searchable verified terms (exact concentration if confirmed, botanical/aroma notes) in both caption and alt text.",
                f"Rule 3: End with post-specific DM trigger ('{post_kw}') separate from bio keyword ('{bio_kw}') once SKU URLs & prices are verified.",
            ],
        }

        catalog_rows_frag = (
            [
                {
                    "category": wp["catalog_category"],
                    "price_range": wp["price"],
                    "hero_sku": wp["title"],
                    "product_url": wp["url"],
                    "scent_family": "[Needs Top / Heart / Base notes sign-off]",
                    "volumes": wp["size_display"],
                    "variant_options": wp.get("variant_options") or "",
                    "brand_copy": wp.get("brand_copy") or "",
                    "fiber_and_origin": "Verify exact concentration %, batch origin & IFRA/allergen sheet",
                    "care_instructions": "Confirm product storage / burn / care instructions",
                    "stock_status": "Pre-filled from website (Verify size, price & stock)",
                    "price_verified_date": "Site read today (Confirm before publish)",
                }
                for wp in web_products[:5]
            ]
            if web_products
            else [
                {
                    "category": "Hero Fragrance SKU (Needs Input)",
                    "price_range": "Needs input (₹ price & ₹/ml)",
                    "hero_sku": "[Add verified Hero SKU name + concentration (if EDP/Extrait) + bottle ml]",
                    "product_url": "[URL needed]",
                    "scent_family": "[Confirm scent family & Top / Heart / Base notes]",
                    "volumes": "[Confirm bottle ml sizes]",
                    "fiber_and_origin": "Verify concentration %, IFRA & allergen labels",
                    "care_instructions": "Cool dark storage away from sunlight & humidity",
                    "stock_status": "Blocked — Needs Catalog Input",
                    "price_verified_date": "Needs input before scheduling",
                },
                {
                    "category": "Sampler / Travel Kit (If Offered — Confirm)",
                    "price_range": "Needs input (if offered)",
                    "hero_sku": "[If a discovery kit / sampler exists, add name & vial count x ml]",
                    "product_url": "[URL needed if offered]",
                    "scent_family": "[Confirm included scent lineup]",
                    "volumes": "[Confirm vial/travel ml variants]",
                    "fiber_and_origin": "Confirm upgrade credit / return terms if offered",
                    "care_instructions": "Test on clean pulse points across 20–30 min drydown",
                    "stock_status": "Conditional — Confirm If Offered",
                    "price_verified_date": "Needs input before scheduling",
                },
            ]
        )

        product_intel = {
            "winning_products": [
                {"product_name": hero_sku_label, "measured_post_signal": f"Sample top feed format: {top_type} ({top_save:.2f}% save clue)", "target_save_rate": "Set after 2–3 live posts", "aov_tier": hero_web["price"] if hero_web else "Needs Price Input (₹ & ₹/ml)", "funnel_role": "Signature Full-Bottle Hero", "why_it_should_convert": "Pair bottle visuals with exact verified note pyramid & occasion fit."},
                {"product_name": trial_sku_label, "measured_post_signal": f"Sample avg feed saves: {_avg_save_pct:.2f}%", "target_save_rate": "Set after 2–3 live posts", "aov_tier": trial_web["price"] if trial_web else "Conditional (If Sampler Exists)", "funnel_role": "Low-Risk Entry (If Offered)", "why_it_should_convert": "If offered, sampler kits reduce blind-buy hesitation vs a full bottle on post #1."},
            ],
            "lagging_products": [
                {"product_name": f"Standalone Moody Bottle Photos ({bot_type})", "underperformance_pct": f"{bot_pct:.2f}% sample {bot_type} baseline", "friction_point": "Missing scent notes, bottle size, concentration, and wear expectations.", "strategic_action": "Replace single bottle stills with note-breakdown Carousels or real wear-test Reels."},
            ],
            "full_catalog_apparel": catalog_rows_frag,
            "brand_services": [
                "If a sampler / discovery voucher exists, state exact credit & expiry terms",
                "Confirm gift wrapping, sample-with-order, and return rules on sealed boxes",
            ],
            "claims_and_services_register": [
                {"claim": "Concentration % & type (if EDP / Extrait / EDT / Attar — confirm exact)", "status": "Needs Input & Verification", "owner_to_confirm": "Product / Formulation Lead", "last_checked": "Pending brand input"},
                {"claim": "Tested skin vs fabric longevity hours (stated real hours only)", "status": "Owner Only (Not on site)", "owner_to_confirm": "Product QA / Wear Log", "last_checked": "Pending brand input"},
                {"claim": "IFRA safety compliance, cruelty-free / vegan & allergen labels", "status": "Owner Only (Not on site)", "owner_to_confirm": "Regulatory & Packaging QA", "last_checked": "Pending brand input"},
                {"claim": "Exact Top / Heart / Base notes & sourcing story", "status": "Owner Only (Sign-off needed)", "owner_to_confirm": "Brand Founder / Perfumer", "last_checked": "Pending brand input"},
                {"claim": "Sampler / discovery kit availability, pricing & voucher terms (if any)", "status": "Pre-filled (Verify)" if trial_web else "Conditional — Confirm", "owner_to_confirm": "E-Commerce Lead", "last_checked": "Pending brand input"},
            ],
            "off_limits_items": [
                "Assuming unconfirmed product types (e.g. Eau de Parfum vs Extrait, or sampler kits) before verified.",
                "Absolute longevity or reach promises ('lasts 24 hours on everyone') without logged real wear-test ranges.",
                "Invented ratings, customer counts, award badges, or medical health claims.",
                "Publishing real buyer testimonials or creator logs without written consent & Paid Partnership disclosure.",
            ],
            "merchandising_strategy": [
                "Do not queue product posts until SKU names, bottle ml, ₹ prices, and note breakdowns are verified.",
                "If a low-risk sampler or travel size exists, feature it as the first step for hesitant first-time buyers.",
            ],
        }

        content_strategy = {
            "recommended_pillars": [
                {"pillar": "Scent Notes & Education", "target_share_pct": 35, "format": "Carousels & Close-up Reels", "execution_formula": "Translate brand mood into clear verified Top, Heart, and Base notes."},
                {"pillar": "Trial & Occasion Pairing", "target_share_pct": 25, "format": "Carousels & Stories", "execution_formula": "Clarify indoor AC vs warm outdoor suitability (and sampler kit if offered)."},
                {"pillar": "Wear Tests & Craft", "target_share_pct": 25, "format": "Reels", "execution_formula": "Timestamped spray-to-drydown check-in stating real tested skin vs fabric hours."},
                {"pillar": "Buyer Proof (Consent-Gated)", "target_share_pct": 15, "format": "Stories & Carousels", "execution_formula": "Verified customer impressions posted only with written consent."},
            ],
            "content_to_eliminate": [
                "Vague poetic stills with no verified notes, bottle size, concentration, or shopping link.",
                "Unsourced 'longest lasting' claims that trigger buyer skepticism in comments.",
                f"Feed posts missing a direct conversion path ({_no_cta_pct}% of sample feed posts lacked clear CTAs).",
            ],
        }

        _reel_storyboard = [
            {"scene": 1, "timecode": "0:00 - 0:02", "duration_sec": 2, "visual_action": "Hold bottle cleanly in natural window light; overlay honest blind-buy question.", "audio_script": "Buying fragrance online feels risky.", "on_screen_text": "BLIND-BUYING PERFUME ONLINE?"},
            {"scene": 2, "timecode": "0:02 - 0:07", "duration_sec": 5, "visual_action": "Macro spray mist + three raw ingredient cards: Top, Heart & Base notes ([Verified Notes TBC]).", "audio_script": "Start with exact top, heart, and base notes first.", "on_screen_text": "TOP / HEART / BASE NOTES"},
            {"scene": 3, "timecode": "0:07 - 0:13", "duration_sec": 6, "visual_action": "Show bottle concentration & ml ([Verified % & ml]) alongside trial size if offered.", "audio_script": "Check verified concentration, bottle size, and trial options before full bottles.", "on_screen_text": "CHECK CONCENTRATION & TRIAL OPTIONS"},
            {"scene": 4, "timecode": "0:13 - 0:19", "duration_sec": 6, "visual_action": "Timestamped pulse-point check-in card showing stated test hours ([Verified Range TBC]).", "audio_script": "Check honest wear hours across warm outdoor weather and AC offices.", "on_screen_text": "HONEST WEAR CHECK-IN"},
            {"scene": 5, "timecode": "0:19 - 0:25", "duration_sec": 6, "visual_action": "Hold verified bottle summary card + prompt DM keyword.", "audio_script": f"Comment {post_kw} for verified product links and bottle pricing.", "on_screen_text": f"COMMENT '{post_kw}' FOR LINKS"},
        ]
        _total_words = sum(len(s["audio_script"].split()) for s in _reel_storyboard)
        _total_sec = sum(s["duration_sec"] for s in _reel_storyboard)
        _wps = round(_total_words / max(1, _total_sec), 2)

        next_post_anatomy = {
            "format": "Blocked Draft Template: 5-Slide Scent Notes Carousel (4:5) | Follow-Up Wear-Test Reel (9:16)",
            "aspect_ratio": "1080 x 1350 px (Carousel) | 1080 x 1920 px (Reel)",
            "hook_duration": "Slide 1 / 0:00–0:02: Direct blind-buy reassurance + verified scent notes",
            "pacing": f"Draft Reel script: {_total_words} spoken words / {_total_sec}s = {_wps} words/sec (<= 2.8 words/sec rule)",
            "audio_strategy": "Silent clean Typography Carousel | Original voiceover + licensed audio for Wear-Test Reel",
            "on_screen_text": "High-contrast note hierarchy in Top 35% safe zone",
            "color_aesthetic": "Warm natural daylight next to raw note props",
            "thumbnail_cover": f"@{handle} Scent Notes Guide Cover (Pending verified SKU photo)",
            "cta_architecture": f"Comment '{post_kw}' for verified product links (kept separate from bio '{bio_kw}')",
        }

        pattern_intel = {
            "capacity_note": f"Cadence planned at ~3 feed posts/wk + supporting Stories. All items stay BLOCKED until @{handle} confirms remaining catalog & owner-only claims.",
            "algorithmic_winning_patterns": [
                {"pattern_name": "Note-pyramid & blind-buy clarity", "source_label": "Category pattern (sample clue)", "retention_metric": f"Top sample {top_type}: {top_pct:.2f}% interacted / {top_save:.2f}% saves", "algorithmic_mechanic": "Showing clear top/heart/base notes makes hesitant buyers save the post to compare later."},
                {"pattern_name": "Low-friction trial path (if offered)", "source_label": "Industry assumption (untested)", "retention_metric": "Untested on live account — measure DM & link clicks over 48h", "algorithmic_mechanic": "If a sampler or travel size is offered, it reduces risk versus asking cold viewers for a full-bottle checkout."},
            ],
            "retention_failure_patterns": [
                {"failure_name": "Abstract luxury moods without notes", "source_label": "From simulated sample", "drop_off_metric": f"Bottom sample {bot_type}: {bot_pct:.2f}% interacted", "remediation": "Pair bottle visuals with verified notes, ml volume, concentration, occasion fit & price."},
                {"failure_name": "Missing CTA or keyword reply", "source_label": "From simulated sample", "drop_off_metric": f"{_no_cta_count} of {_feed_count} sample feed posts lacked a shopping prompt", "remediation": f"End every post with IG Product Tags + post keyword '{post_kw}' once catalog URLs confirm."},
            ],
        }

        working_ips = [
            {"ip_title": "The Scent Pyramid (Notes Without Jargon)", "source_label": "Template Series (Blocked)", "series_premise": "One hero bottle broken into verified Top, Heart, Base notes + ideal weather & occasion.", "target_er_pct": "Baseline pending live Insights", "recommended_cadence": "Post 1/wk (Hold until notes/SKUs confirmed)", "first_episode_concept": f"{hero_sku_label}: 3 verified notes, where it works best, and honest wear range."},
            {"ip_title": "First-Purchase Buyer Check", "source_label": "Template Series (Blocked)", "series_premise": "How to pick cleanly online (or test vials over 48h if a sampler kit exists).", "target_er_pct": "Baseline pending live Insights", "recommended_cadence": "Post 2/wk (Confirm if sampler exists)", "first_episode_concept": "3 steps to evaluate scent progression cleanly on clean skin before picking a full bottle."},
            {"ip_title": "Hours On Skin — Honest Wear Log", "source_label": "Template Series (Blocked)", "series_premise": "Timestamped spray-to-drydown Reel logging real skin vs fabric hours (no exaggerated claims).", "target_er_pct": "Baseline pending live Insights", "recommended_cadence": "Post 3/wk (Requires wear log + shoot)", "first_episode_concept": "2 sprays on wrist vs cotton collar: honest check-ins at Hour 1, Hour 4 & evening."},
        ]

        market_trends = [
            {"trend_title": "Online Blind-Buy Hesitation", "consumer_behavior": "Fragrance shoppers hesitate to buy full bottles online without verified note profiles & wear transparency.", "growth_opportunity": "Pair honest note pyramids + ₹/ml clarity (and a sampler option if offered)."},
            {"trend_title": "Indian Humidity vs AC Office Wear", "consumer_behavior": "Scents behave differently in humid outdoor commutes vs cold indoor offices.", "growth_opportunity": "Label each SKU transparently by weather, spray count & occasion."},
        ]

        tagline_display = web_tagline if web_tagline else "[Verify official brand tagline, positioning & story]"
        brand_positioning = {
            "current_perception": f"{b_name} (@{handle}) — Catalog spans {detected_cats_str}. {tagline_display}",
            "competitor_landscape": f"Benchmarked peers (simulated templates — verify live): {peer_str}.",
            "brand_white_space": "Narrative Scent Navigation: Pairing story-led occasions with clear verified notes, sizing & honest wear logs." if is_story_led else "Proof-First Scent Clarity: Transparent notes, real weather wear guidance & clear sizing/pricing without exaggerated claims.",
            "monopoly_wedge": "Capture verified 48h baseline post metrics after catalog & claims sign-off before locking growth targets.",
        }

        icp_profile = {
            "persona_name": "Composite Persona: Fragrance Explorer & Considered Gift Buyer (Illustrative only)",
            "roles": ["Metro Professional", "Considerate Gift Buyer", "Niche Scent Explorer"],
            "demographics": "Verify actual buyer age, gender & top city split via Instagram Insights & checkout data",
            "income_level": "Verify customer AOV & repeat rate via order history",
            "psychographics": [
                "Evaluates scent character, ingredients & notes rather than hype slogans",
                "Skeptical of exaggerated '24-hour beast mode' longevity claims",
            ],
            "buying_triggers": ["Seasonal weather shift", "Personal milestone / gifting calendar", "Replacing an everyday bottle"],
            "core_objections": [
                "Will it actually last in Indian weather? -> Honest timestamped wear log (stated hours only)",
                "Will I like the scent blind-buying online? -> Verified note pyramid + sampler kit path (if offered)",
                "Authenticity, IFRA safety & skin sensitivity -> Verified concentration %, IFRA & allergen disclosures",
                "Is it safe to gift? -> Verified packaging details & sealed-box return/exchange rules",
            ],
        }

        stp_framework = {
            "segmentation": [
                {"segment": "First-Time Skeptical Shoppers", "profile": "Hesitant to blind-buy a full bottle online", "wardrobe_need": trial_sku_label if trial_web else "Clear note guide + sampler kit / travel size (if offered)."},
                {"segment": "Signature Daily Wearers", "profile": "Seeking a distinct scent suited to local climate", "wardrobe_need": hero_sku_label},
                {"segment": "Occasion Gifters", "profile": "Buying presents without knowing exact scent taste", "wardrobe_need": "Verified gift options (if offered) + sealed return policy."},
            ],
            "targeting": "Confirm real buyer split via Instagram Insights & order exports before setting ad segments.",
            "positioning_statement": f"For shoppers comparing {b_name} online, present verified notes, concentration & honest wear testing clearly (pending owner sign-off).",
        }

        desire_elements = [
            {"requirement_tier": "Mandatory Gate", "element": "Verified SKU Name, Bottle ml, Concentration & ₹ Price", "why_buyers_demand_it": "Prevents publishing placeholders or wrong ₹/ml math.", "execution_spec": "Confirm hero SKU, exact ml volume, concentration (if EDP/Extrait/Attar), and verified ₹ price."},
            {"requirement_tier": "Mandatory Gate", "element": "Top / Heart / Base Note Pyramid & Weather Fit", "why_buyers_demand_it": "Online buyers rely on concrete notes instead of poetic guesswork.", "execution_spec": "Confirm 3 verified notes + indoor AC vs warm outdoor suitability."},
            {"requirement_tier": "Trust & Compliance", "element": "Honest Stated Wear Hours + IFRA / Allergen Docs", "why_buyers_demand_it": "Skeptical buyers distrust unverified longevity promises.", "execution_spec": "Website cannot show these — confirm tested wear hours & IFRA/allergen docs in Claims Register."},
            {"requirement_tier": "Conversion Path", "element": "Verified SKU URL & Distinct DM Keyword", "why_buyers_demand_it": "Routes high-intent buyers straight to checkout with clean attribution.", "execution_spec": f"Wire post keyword '{post_kw}' (separate from bio '{bio_kw}') strictly to verified URLs ({hero_url_val})."},
        ]

        brand_voice = {
            "tone_words": (["Narrative", "Warm", "Sensory", "Honest specs"] if is_story_led else ["Clear", "Sensory", "Honest", "Zero hype"]),
            "language_policy": (
                "Website copy reads story-led — open Slide 1 / captions with the narrative moment/scene, then follow immediately with verified notes, size & ₹ price."
                if is_story_led
                else "Plain English pairing verified scent notes & real specs without unproven superlatives."
            ),
            "emoji_rule": "At most 1–2 functional icons (e.g. 📍 or 🔗); never spam hype emojis.",
            "good_caption_example": f"[DRAFT — Verify Notes, Size/ml & Wear Hours First]\n[Open with story scene if brand-matched] {hero_sku_label}\n1. Top / Heart / Base notes: [Confirm exact note progression]\n2. Tested wear: [Confirm stated skin vs clothes hours]\n3. Next option: {trial_sku_label}\nComment '{post_kw}' for verified direct links.",
            "bad_caption_example": "OMG BEAST MODE PERFUME!! Unbeatable all-day beast mode guaranteed!! Tap link in bio for VIP perks!!",
        }

        conversion_baselines = [
            {"metric": "Monthly Tracked IG Link Clicks", "current_baseline": "Needs Input (Connect GA4 + Bio/DM UTMs)", "target_q1_2027": "Log first 2–3 verified posts, then set targets"},
            {"metric": "Product-Link / Trial-to-Order Rate", "current_baseline": "Needs Input (Track UTMs to checkout)", "target_q1_2027": "Establish baseline from first 30 days"},
            {"metric": "DM Keyword Reply Rate", "current_baseline": "Needs Input (Connect comment-to-DM tracking)", "target_q1_2027": "Compare post keyword vs bio keyword baselines"},
        ]

        agent_approval_rules = {
            "autonomous_allowed": [
                "Pre-fill SKU titles, ml variants & ₹ prices from live public product pages (human still verifies stock & selection)",
                "Check drafts for unsourced numbers, unverified longevity promises, or cross-brand leaks",
            ],
            "human_approval_required": [
                "Signing off on Top/Heart/Base notes, real wear-test hours log, and IFRA/allergen documentation",
                "Confirming sampler/discovery kit availability & verified collection URL for IG bio",
                "Any creative shoot, bundle pricing, or paid boost spend",
            ],
        }

        _caption_draft = (
            "[DRAFT TEMPLATE — BLOCKED UNTIL REMAINING INPUTS ARE SIGNED OFF]\n\n"
            "Buying fragrance online without smelling it first?\n"
            f"Featured SKU: {hero_sku_label}.\n\n"
            "Before you order:\n"
            "1. Top / Heart / Base notes: [Owner sign-off needed — insert verified 3-note breakdown].\n"
            "2. Real wear profile: [Owner only — insert stated skin/fabric test hours, never 'all day'].\n"
            f"3. Trial / selection path: {trial_sku_label}.\n\n"
            f"Comment '{post_kw}' once live links & notes are confirmed (kept separate from bio '{bio_kw}')."
        )
        _pre_flight_gates = [
            {"gate": "1. Website Catalog Pre-Fill vs Manual SKU Input", "status": "PRE-FILLED FROM SITE (VERIFY)" if has_web_skus else "BLOCKED — NEEDS INPUT", "detail": f"Pre-filled {len(web_products)} SKU(s) from {site}; verify hero pick & stock." if has_web_skus else f"Could not fetch live SKUs from {site} — fill rows 1–4 in Intake Form."},
            {"gate": "2. Owner-Only Claims (Notes, Wear Hours & IFRA)", "status": "BLOCKED — NEEDS OWNER SIGN-OFF", "detail": "Website cannot prove real skin/fabric wear hours, IFRA/allergen docs, or signed-off note pyramids — fill rows 6–7 in Intake Form."},
            {"gate": "3. Bio Link & Verified URLs", "status": "PRE-FILLED COLLECTION" if web_collections else "NEEDS VERIFIED URL", "detail": f"Candidate collection: {verified_col_url}" if web_collections else f"Replace root homepage ({site}) with a verified collection/bestseller URL."},
            {"gate": "4. Reel Script Pacing Check", "status": "PASS (Template Pacing)", "detail": f"Draft wear-test script: {_total_words} spoken words / {_total_sec}s = {_wps} words/sec (<= 2.8 limit)."},
        ]

        _missing_short = (
            f"Website pre-filled {len(web_products)} SKU(s). Fill only the remaining owner items in the Intake Table below: wear-test hours, IFRA/allergen docs, and Top/Heart/Base note sign-off."
            if has_web_skus
            else f"Fill the 7-row Intake Table below (Hero SKU, ml, ₹ price, verified links, sampler status if offered, note breakdown & honest wear hours)."
        )

        next_post_plan = {
            "selected_episode": "The Scent Pyramid — Draft Template (Blocked Until Remaining Intake Rows Signed Off)",
            "title": "[Blocked Template] Before You Blind-Buy: Scent Notes & Honest Wear Check",
            "owner_card": {
                "post_this": f"HOLD / DO NOT PUBLISH: 5-Slide Carousel template for @{handle} featuring {hero_web['title'] if hero_web else 'Hero SKU'} — Comment '{post_kw}'.",
                "why": f"Simulated fragrance sample puts {top_type} ahead ({top_pct:.2f}% interacted / {top_save:.2f}% saves vs {bot_pct:.2f}% {bot_type}) while answering buyers' #1 online worry: exact notes and real wear hours.",
                "expected_result": "Once unlocked and posted, log your first 48h baseline (saves, DM replies & verified product clicks) across 2–3 real posts before setting numeric targets.",
                "what_we_need_from_you": _missing_short,
            },
            "owner_intake_form": owner_intake_form,
            "product_tags": f"Tag {hero_sku_label} — {hero_url_val} once size & stock verify before publish",
            "goal_metric": "Locked pending intake sign-off — once live, capture first 48h baseline for saves, DMs & clicks.",
            "why_this_post": "Structured note breakdowns + verified concentration & wear logs address online blind-buy hesitation cleanly without unverified claims.",
            "target_segment": "First-Time Skeptical Shoppers & Gift Buyers",
            "product_featured": hero_sku_label,
            "target_customer_occasion": "Online buyers comparing fragrances remotely for daily wear, warm humidity, or gifting.",
            "format": "Blocked Draft: 5-Slide Scent Notes Carousel (4:5) | Follow-Up Wear-Test Reel (9:16)",
            "pillar": "Scent Notes & Education",
            "hook_summary": "Address blind-buy hesitation upfront: verified note pyramid, stated wear profile, and low-risk trial option (if offered).",
            "proof_element": "Verified note breakdown + ml/₹-per-ml clarity + timestamped pulse-point wear check-in once supplied.",
            "body_summary": "5 clear slides: (1) Blind-buy hook, (2) Verified Top/Heart/Base notes, (3) Weather & occasion fit, (4) Verified concentration, ml & wear hours, (5) Verified CTA.",
            "visual_direction": "Natural daylight bottle stills alongside raw note props; pulse-point wear clip for Reel.",
            "post_time_slot": "Blocked — test morning/evening slots once SKUs & Insights confirm",
            "avoid_list": "Assuming unconfirmed product types/sampler sets, guessed /collections/ URLs, unverified wear hours, invented ratings.",
            "success_target": "Blocked on intake sign-off: capture 48h baseline after launch; set numeric targets after 2–3 real posts.",
            "boost_trigger": "ONLY after catalog verifies, Insights & website purchase tracking confirm active, and 2–3 real posts set an organic baseline.",
            "pinned_comment": f"[Template] Comment '{post_kw}' once verified product URLs & prices are confirmed.",
            "carousel_auto_publish_tier": {
                "tier_label": "Blocked Carousel Draft — Requires Verified SKU, Notes & Wear Claims Before Queueing",
                "scheduled_slot": "BLOCKED (Needs Intake Sign-Off)" if not gate_passed else "Ready For Human Approval",
                "slides": [
                    {"slide": 1, "headline": f"Before You Order {hero_web['title'] if hero_web else '[Hero Fragrance Name]'}: 3 Checks", "visual": "Clean daylight bottle still + verified price/ml badge once confirmed."},
                    {"slide": 2, "headline": "Note Pyramid: Verified Top, Heart & Base Breakdown", "visual": "Visual note cards showing brand-signed Top, Heart & Base notes (zero guesswork)."},
                    {"slide": 3, "headline": "Climate & Occasion Fit (AC Office vs Humid Weather)", "visual": "Clear weather/setting guide matching the verified scent weight."},
                    {"slide": 4, "headline": "Bottle ml, Verified Concentration & Honest Wear Hours", "visual": f"{hero_sku_label} — confirm concentration type (e.g. if EDP/Extrait/Attar) & real stated wear hours."},
                    {"slide": 5, "headline": f"Next Step — Comment '{post_kw}' for Verified Links", "visual": f"Include {trial_sku_label} if offered + post keyword '{post_kw}' (distinct from bio '{bio_kw}')."},
                ],
            },
            "creator_shoot_tier_label": "Follow-Up Wear-Test Reel Template (Requires Verified Wear Log + Studio Shoot)",
            "target_objective": "Unlock baseline tracking once intake rows & live insights confirm",
            "pacing_spec": f"Template pacing: {_total_words} words / {_total_sec}s ({_wps} wps <= 2.8 max)",
            "hook_scene": "0:00–0:02: Bottle held in window light — 'Buying fragrance online feels risky.'",
            "storyboard": _reel_storyboard,
            "caption_copy": _caption_draft,
            "alt_text_seo": f"@{handle} scent notes buyer check carousel draft — pending verified SKU, notes and wear log.",
            "cta_keyword": post_kw,
            "owner_approval_checks": [
                {"check": "Website Pre-Fill vs Hero SKU Selection", "status": "PRE-FILLED (CONFIRM HERO)" if has_web_skus else "BLOCKED — NEEDS INPUT", "detail": f"Hero: {hero_sku_label} | Link: {hero_url_val}"},
                {"check": "Owner-Only Claims (Notes, Wear Hours, IFRA)", "status": "BLOCKED — OWNER SIGN-OFF", "detail": "Supply exact Top/Heart/Base notes, real stated wear hours (skin vs fabric) & IFRA/allergen confirmation."},
                {"check": "Sampler / Trial Kit Status", "status": "PRE-FILLED (VERIFY)" if trial_web else "CONDITIONAL — CONFIRM", "detail": trial_sku_label},
                {"check": "Instagram Insights / Real Post Export", "status": "NEEDS REAL DATA", "detail": f"Current audit uses a {_post_count}-item simulated category sample until real posts connect."},
            ],
            "pre_flight_gates": _pre_flight_gates,
            "pre_flight_checks": [f"[{g['status']}] {g['gate']}: {g['detail']}" for g in _pre_flight_gates],
            "dm_automation_spec": {
                "trigger_word": post_kw,
                "instant_response": (
                    f"[HOLD UNTIL OWNER SIGNS OFF REMAINING INTAKE ITEMS FOR @{handle}]\n\n"
                    f"1) Hero SKU link: {hero_url_val} ({hero_sku_label})\n"
                    f"2) Trial / sampler path (if offered): {trial_url_val} ({trial_sku_label})\n"
                    "3) Signed-off note summary & verified wear/storage guidance."
                ),
            },
            "story_support_plan": {
                "frame_1": "Poll Sticker (Blocked until SKU verified): 'Looking for an everyday daytime scent or an evening pick? [Daytime / Evening]'",
                "frame_2": f"Direct Link Sticker -> {hero_url_val} (add only after verified; separate from bio '{bio_kw}')",
            },
            "success_metrics_48h": {
                "baseline_rule": "Blocked until remaining intake items verify; once live, log 48h counts over 2–3 real posts first.",
                "save_rate_log": "Log 48h saves / views once live",
                "dm_keyword_replies_log": f"Log '{post_kw}' DMs separately from bio '{bio_kw}'",
                "link_clicks_log": "Log UTM clicks to verified SKU links",
                "cart_and_orders_log": "Log verified orders from UTM links",
            },
        }

        _blocked_status = "Blocked (Needs Intake Sign-Off)" if not gate_passed else "Needs 1-Click Approval"
        _can_sched = bool(gate_passed)
        content_calendar = [
            {"day": "Day 1 (Tue)", "scheduled_time": "TBD (Test Slot)", "format": "Carousels", "series": "The Scent Pyramid", "pillar": "Scent Notes & Education", "tier": "Needs Intake Sign-Off", "hero_sku": hero_sku_label, "hook": "Before you blind-buy: verified Top, Heart & Base notes breakdown.", "caption": "Locked until SKU, ml, ₹ price & notes sign off.", "cta": f"Comment '{post_kw}' (post keyword)", "goal_target": "Log 48h saves, DMs & link clicks once live", "result_vs_target": "Complete Intake -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 2 (Wed)", "scheduled_time": "TBD (Evening)", "format": "Stories", "series": "Buyer Pulse", "pillar": "Trial & Occasion Pairing", "tier": "Stories (Needs URL)", "hero_sku": trial_sku_label, "hook": "Two-scent preference poll linking to verified trial/hero SKU.", "caption": "Locked until verified URL & sampler availability confirm.", "cta": "Poll + Verified Link Sticker", "goal_target": "Log 24h poll replies & link CTR once live", "result_vs_target": "Verify Link -> Post Story -> Log 24h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 4 (Fri)", "scheduled_time": "TBD (Test Slot)", "format": "Reels", "series": "Hours On Skin", "pillar": "Wear Tests & Craft", "tier": "Needs Shoot + Wear Log", "hero_sku": hero_sku_label, "hook": "Timestamped spray-to-drydown check across real stated hours.", "caption": "Locked until owner supplies real wear-test hours.", "cta": f"Comment '{post_kw}' + IG Tags", "goal_target": "Log 48h 3s hold, saves & SKU clicks", "result_vs_target": "Verify Wear Log + Shoot -> Log 48h", "status": _blocked_status, "can_schedule": False, "requires_approval": True},
            {"day": "Day 6 (Sun)", "scheduled_time": "TBD (Evening)", "format": "Carousels", "series": "First-Purchase Buyer Check", "pillar": "Trial & Occasion Pairing", "tier": "Needs Intake Sign-Off", "hero_sku": trial_sku_label, "hook": "How to evaluate a new scent on clean skin over 48h before full commitment.", "caption": "Locked until trial option (if offered) & pricing verify.", "cta": "Link Tag + Post Keyword", "goal_target": "Log 48h saves & verified clicks", "result_vs_target": "Confirm Trial Option -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 8 (Tue)", "scheduled_time": "TBD (Test Slot)", "format": "Carousels", "series": "The Scent Pyramid", "pillar": "Wear Tests & Craft", "tier": "Needs QA Sign-off", "hero_sku": "[SKU #2 — Confirm from Catalog]", "hook": "Key note pairing & drydown guide without unverified promises.", "caption": "Locked until IFRA/sourcing & notes sign off.", "cta": "Save Post + Verified Link", "goal_target": "Log 48h saves & compare vs Day 1", "result_vs_target": "Verify Claims -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 9 (Wed)", "scheduled_time": "TBD (Evening)", "format": "Stories", "series": "Weather & Occasion", "pillar": "Trial & Occasion Pairing", "tier": "Stories (Needs URL)", "hero_sku": "[Day vs Evening Pair — TBC]", "hook": "AC office spray placement vs warm outdoor wear tips.", "caption": "Locked until SKUs & verified URLs confirm.", "cta": "Poll + Verified Link Sticker", "goal_target": "Log 24h replies & Story CTR", "result_vs_target": "Verify URLs -> Post Story -> Log 24h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 11 (Fri)", "scheduled_time": "TBD (Test Slot)", "format": "Reels", "series": "First-Purchase Buyer Check", "pillar": "Scent Notes & Education", "tier": "Needs Shoot + SKUs", "hero_sku": "[2-SKU Comparison — TBC]", "hook": "Comparing two scent profiles cleanly by note family & setting.", "caption": "Locked until both SKUs, ml & ₹ prices verify.", "cta": "Comment Keyword + IG Product Tags", "goal_target": "Log 48h saves & multi-SKU clicks", "result_vs_target": "Verify SKUs + Shoot -> Log 48h", "status": _blocked_status, "can_schedule": False, "requires_approval": True},
            {"day": "Day 13 (Sun)", "scheduled_time": "TBD (Evening)", "format": "Carousels", "series": "Gifting & Care", "pillar": "Product & Discovery Offers", "tier": "Needs Packaging Verify", "hero_sku": "[Gift Option (If Offered) — TBC]", "hook": "Bottle details, safe gifting rules & return clarity.", "caption": "Locked until gift packaging & return policy verify.", "cta": "IG Tags + Verified Link", "goal_target": "Log 48h saves & gifting inquiries", "result_vs_target": "Verify Terms -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
        ]

        paid_performance = {
            "whitelisting_criteria": "HOLD: Do not run paid boosts until intake items verify, site purchase tracking is active, and 2–3 real posts establish an organic baseline.",
            "daily_test_budget": "Set modest test cap (e.g. ₹500–₹1,000/day) only after organic baseline confirms",
            "targeting_audiences": ["Broad + past verified site buyers", "90-day Instagram engagers", "Gifting window buyers (seasonal)"],
            "target_roas": "Calculate your break-even return floor from gross margin, shipping & AOV before launching any ad",
            "fatigue_threshold": "Pause any test below your margin break-even floor or if frequency passes 2.2",
        }

    # 3. Dynamic Category Engine (Streetwear, Skincare/Beauty, Fashion, Fitness & General D2C)
    # Enforces zero unsourced claims, zero Rare Rabbit leaks, and strict Data-Sufficiency Gating.
    else:
        is_streetwear = any(k in category or k in clean_h for k in ("souled", "bewakoof", "snitch", "streetwear", "urban", "graphic"))
        is_skincare = any(k in category or k in clean_h for k in ("skincare", "beauty", "cosmetic", "hair", "body", "glow", "skin"))
        is_fashion_other = any(k in category or k in clean_h for k in ("fashion", "apparel", "menswear", "womenswear", "clothing", "shoe", "watch", "jewel"))

        top_pct = float(_top_post.get("engagement_rate_pct") or 0)
        top_type = _friendly_format_label(_top_post.get("media_type") or "CAROUSEL_ALBUM")
        top_save = float(_top_post.get("save_rate_pct") or 0)
        sec_pct = float(_second_post.get("engagement_rate_pct") or 0)
        bot_type = _friendly_format_label(_bottom_post.get("media_type") or "IMAGE")
        bot_pct = float(_bottom_post.get("engagement_rate_pct") or 0)

        hero_web = web_products[0] if web_products else None
        hero_sku_url = hero_web["url"] if hero_web else "[URL needed]"
        verified_col_url = web_collections[0] if web_collections else f"[URL needed — confirm collection page on {site}]"

        if is_skincare:
            cat_label = "Skincare & Beauty"
            hero_sku_ph = "[Needs Input: Hero Treatment / Cleanser (ml & ₹ Price)]"
            entry_sku_ph = "[Needs Input: Travel / Starter Mini Size (ml & ₹ Price)]"
            worry_list = [
                "Will this suit sensitive / acne-prone skin? -> Patch-test guidance & full INCI list",
                "Are active percentages real & tested? -> Verified % concentration & usage frequency (no medical cure claims)",
                "Texture & white-cast in humid light -> Honest unretouched daylight texture clip",
            ]
            claims_list = [
                {"claim": "Active % concentration & pH range", "status": "Needs Input & Verification", "owner_to_confirm": "Formulation / Regulatory QA", "last_checked": "Pending brand input"},
                {"claim": "Dermatologically tested / patch-test report", "status": "Needs Input & Verification", "owner_to_confirm": "Clinical / Compliance Lead", "last_checked": "Pending brand input"},
                {"claim": "Hero SKU sizes (ml), ₹ price & live URL", "status": "Needs Input & Verification", "owner_to_confirm": "E-Commerce Lead", "last_checked": "Pending brand input"},
            ]
            default_peers_str = ", ".join(_bench_peers) if _bench_peers else "@minimalist__in, @dotandkey.skincare, @plumgoodness"
        elif is_streetwear or is_fashion_other:
            cat_label = "Streetwear & Youth Apparel" if is_streetwear else "Apparel & Lifestyle"
            hero_sku_ph = "[Needs Input: Hero Garment SKU (Sizes & ₹ Price)]"
            entry_sku_ph = "[Needs Input: Entry Essential / Bundle SKU (₹ Price)]"
            worry_list = [
                "Fit & sizing across different body builds -> Real chest/shoulder size chart on product page",
                "Fabric thickness (GSM) & shrink after wash -> Verified fabric % & cold-wash care notes",
                "Color accuracy & stitching finish -> Honest daylight close-up stills (zero heavy filter)",
            ]
            claims_list = [
                {"claim": "Fabric GSM / fiber composition %", "status": "Needs Input & Verification", "owner_to_confirm": "Merchandising & Sourcing QA", "last_checked": "Pending brand input"},
                {"claim": "Verified ₹ prices, size range & live /products/ URLs", "status": "Needs Input & Verification", "owner_to_confirm": "E-Commerce Lead", "last_checked": "Pending brand input"},
                {"claim": "Exchange / return window SLA", "status": "Needs Input & Verification", "owner_to_confirm": "Support / Ops Lead", "last_checked": "Pending brand input"},
            ]
            default_peers_str = ", ".join(_bench_peers) if _bench_peers else "@snitch.co.in, @thesouledstore, @bewakoofofficial"
        else:
            cat_label = brand_profile.get("category") or "Direct-to-Consumer Brand"
            hero_sku_ph = f"[Needs Input: {b_name} Hero Product SKU & Verified ₹ Price]"
            entry_sku_ph = f"[Needs Input: {b_name} Entry / Starter SKU & ₹ Price]"
            worry_list = [
                "Specs, ingredients & real sizing -> Publish verified product specs before promotional claims",
                "Does it work as shown? -> Unretouched daylight demo showing exact use case",
                "Price, delivery & return policy -> Clear verified ₹ price + return terms in caption/DM",
            ]
            claims_list = [
                {"claim": "Verified SKU names, variants & exact ₹ prices", "status": "Needs Input & Verification", "owner_to_confirm": "Catalog / E-Commerce Lead", "last_checked": "Pending brand input"},
                {"claim": "Material, ingredient, or performance test proof", "status": "Needs Input & Verification", "owner_to_confirm": "Product / QA Lead", "last_checked": "Pending brand input"},
                {"claim": "Shipping, warranty & return policy details", "status": "Needs Input & Verification", "owner_to_confirm": "Operations Lead", "last_checked": "Pending brand input"},
            ]
            default_peers_str = ", ".join(_bench_peers) if _bench_peers else f"Category peers for @{handle} (connect Graph API or enter handles)"

        calendar_guardrails_note = (
            f"All rows stay BLOCKED until @{handle} supplies verified product list, ₹ prices & claims • "
            f"Cadence fits ~3 feed posts/wk + Stories • Bio keyword '{bio_kw}' is separate from post keyword '{post_kw}'."
        )

        keyword_intel = {
            "sample_disclaimer": (
                f"Simulated {cat_label} sample ({_post_count} items — not live @{handle} post history). "
                "SKU names, prices & specific proof claims remain gated until verified inputs are supplied."
            ),
            "winning_keywords": [
                {"keyword": f"{b_name} how-to / buyer guide", "avg_er_pct": f"{top_pct:.2f}% (Sample {top_type})", "save_multiplier": f"{top_save:.2f}% save rate (Sample)", "intent_level": "High Bookmark Intent", "rationale": "Practical buyer checklists outperform generic announcements in simulated category samples."},
                {"keyword": "Spec, variant & care transparency", "avg_er_pct": f"{sec_pct:.2f}% (Sample #2)", "save_multiplier": f"{_avg_save_pct:.2f}% avg sample saves", "intent_level": "Trust & Conversion", "rationale": "Exact ingredients/specs & size details remove pre-purchase hesitation."},
                {"keyword": "Honest real-use comparison", "avg_er_pct": "Untested (Measure on live Reels)", "save_multiplier": "Untested", "intent_level": "Consideration", "rationale": "Direct visual demonstration beats abstract adjectives."},
            ],
            "losing_keywords": [
                {"keyword": "Unverified superlatives ('Best in class')", "avg_er_pct": "Blocked Rule", "bounce_rate_pct": "High compliance risk", "fatigue_verdict": "Unsourced Claim Blocked", "rationale": "Never publish superlatives, star ratings, or percentages without a verifiable external source."},
                {"keyword": "New drop live / Check bio", "avg_er_pct": f"{bot_pct:.2f}% ({bot_type} clue)", "bounce_rate_pct": "Low reply intent", "fatigue_verdict": "Zero Utility", "rationale": "Passive copy with no buyer benefit or post-specific DM trigger gets scrolled past."},
            ],
            "copywriting_rules": [
                "Rule 1: Open with a concrete buyer question or benefit on line 1; put verified [Product Name] & [₹ Price] on line 2.",
                "Rule 2: Replace hype adjectives with verified materials, specs, or tested usage details.",
                f"Rule 3: End every feed post with post-specific DM trigger '{post_kw}' (distinct from bio keyword '{bio_kw}').",
            ],
        }

        if hero_web:
            hero_sku_ph = f"{hero_web['title']} — {hero_web['size_display']}, {hero_web['price']}"
        size_q_else = (
            f"What pack size / ml / g is {hero_web['title']}?"
            if hero_web and not hero_web["is_real_size"]
            else "Confirm flagship SKU, size/variant & live price"
        )
        owner_intake_form_else = [
            {"field": "1. Hero Product & Size", "status": "Needs Size" if (hero_web and not hero_web["is_real_size"]) else ("Pre-filled (Verify)" if hero_web else "Needs Input"), "value": hero_sku_ph, "owner_check": size_q_else},
            {"field": "2. Verified Product URL", "status": "Pre-filled (Verify)" if hero_web else "Needs Input", "value": hero_sku_url, "owner_check": "Confirm working product link"},
            {"field": "3. Entry / Trial SKU", "status": "Conditional — Confirm", "value": entry_sku_ph, "owner_check": "Confirm if a starter or trial pack exists"},
            {"field": "4. Collection / Bio Link URL", "status": "Pre-filled (Verify)" if web_collections else "Needs Input", "value": verified_col_url, "owner_check": "Replace homepage root in IG bio"},
            {"field": "5. Claims, Specs & Policies", "status": "Owner Only (Not on site)" if hero_web else "Needs Input", "value": "[Confirm specs, ingredients/material %, testing proof & return SLA]", "owner_check": "Required before queuing copy"},
        ]

        _catalog_else = (
            [
                {
                    "category": wp["catalog_category"],
                    "price_range": wp["price"],
                    "hero_sku": wp["title"],
                    "product_url": wp["url"],
                    "variants": wp["size_display"],
                    "variant_options": wp.get("variant_options") or "",
                    "brand_copy": wp.get("brand_copy") or "",
                    "fiber_and_origin": "Verify material / ingredients & QA certs",
                    "care_instructions": "Confirm care / usage guidance",
                    "stock_status": "Pre-filled from website (Verify size & stock)",
                    "price_verified_date": "Site read today (Confirm before publish)",
                }
                for wp in web_products[:4]
            ]
            if web_products
            else [
                {
                    "category": f"Hero Line — {cat_label}",
                    "price_range": "Needs input (Verified ₹)",
                    "hero_sku": hero_sku_ph,
                    "product_url": "[URL needed]",
                    "variants": "size unknown — confirm ml / sizes",
                    "variant_options": "",
                    "brand_copy": "",
                    "fiber_and_origin": "Verified material / ingredients / QA cert required",
                    "care_instructions": "Verified care / usage guidance required",
                    "stock_status": "Blocked — Needs Catalog Input",
                    "price_verified_date": "Needs input before publish",
                }
            ]
        )

        product_intel = {
            "winning_products": [
                {"product_name": hero_sku_ph, "measured_post_signal": f"Top sample {top_type}: {top_save:.2f}% saves", "target_save_rate": "Set after 2–3 real posts", "aov_tier": hero_web["price"] if hero_web else "Needs Price Input", "funnel_role": "Core Flagship SKU", "why_it_should_convert": "Clear spec breakdown + verified URL removes checkout friction."},
                {"product_name": entry_sku_ph, "measured_post_signal": f"Avg sample feed saves: {_avg_save_pct:.2f}%", "target_save_rate": "Set after 2–3 real posts", "aov_tier": "Conditional (If Offered)", "funnel_role": "First-Time Buyer Gateway", "why_it_should_convert": "Lower entry price (if offered) lowers hesitation for new Instagram visitors."},
            ],
            "lagging_products": [
                {"product_name": f"Single Static Stills ({bot_type} posts without specs)", "underperformance_pct": f"{bot_pct:.2f}% sample {bot_type}", "friction_point": "Lacks buyer detail, pricing, and clear shopping CTA.", "strategic_action": "Upgrade stills into 4–5 slide educational Carousels or real-use Reels."},
            ],
            "full_catalog_apparel": _catalog_else,
            "brand_services": ["Confirm active exchange/return policy, shipping SLA, and support channels before citing them in copy."],
            "claims_and_services_register": claims_list,
            "off_limits_items": [
                "Any unsourced percentage, rating, customer count, or '90% of people' statistic.",
                "Unverified superlatives ('best', 'guaranteed', 'miracle') or unapproved urgency ('only 2 left').",
                "Customer/creator testimonials without written release & Paid Partnership disclosure.",
            ],
            "merchandising_strategy": [
                f"Block automated scheduling until @{handle} supplies verified SKUs, variants, and exact ₹ prices.",
                "Cross-link hero product posts with entry-level starter or bundle options inside Slide 4–5 once verified.",
            ],
        }

        content_strategy = {
            "recommended_pillars": [
                {"pillar": "Buyer Checklists & How-To Guides", "target_share_pct": 35, "format": "4:5 Carousels", "execution_formula": "3 visual checks or selection rules buyers can save before ordering."},
                {"pillar": "Real-Use Demo & Wear/Fit Proof", "target_share_pct": 30, "format": "9:16 Reels", "execution_formula": "Open-shade real usage showing texture, scale & honest performance."},
                {"pillar": "Craft, Specs & Ingredient Transparency", "target_share_pct": 20, "format": "Carousels & Reels", "execution_formula": "Close-up detail of materials, batch QA & proper care."},
                {"pillar": "Customer Proof (Consent-Gated)", "target_share_pct": 15, "format": "Stories & Carousels", "execution_formula": "Real customer stories posted only with written consent."},
            ],
            "content_to_eliminate": [
                "Generic filler templates with no specific SKU, variant, or verified benefit.",
                f"Feed captions missing an explicit DM/link CTA ({_no_cta_pct}% of sample posts missed a prompt).",
            ],
        }

        _reel_storyboard = [
            {"scene": 1, "timecode": "0:00 - 0:02", "duration_sec": 2, "visual_action": f"Hold {b_name} product in natural window light; open on buyer question.", "audio_script": "Three things to check first.", "on_screen_text": "3 CHECKS BEFORE YOU BUY"},
            {"scene": 2, "timecode": "0:02 - 0:08", "duration_sec": 6, "visual_action": "Macro detail of verified texture, label, or construction.", "audio_script": "Check one: inspect real materials and verified label details up close.", "on_screen_text": "1. VERIFIED SPECS & TEXTURE"},
            {"scene": 3, "timecode": "0:08 - 0:15", "duration_sec": 7, "visual_action": "Daylight real-life scale or usage test without studio distortion.", "audio_script": "Check two: watch how it performs in real daylight use.", "on_screen_text": "2. DAYLIGHT USE TEST"},
            {"scene": 4, "timecode": "0:15 - 0:22", "duration_sec": 7, "visual_action": "Variant, sizing, or care summary graphic next to the product.", "audio_script": "Check three: match your variant and verified ₹ price before checkout.", "on_screen_text": "3. VARIANT & PRICE GUIDE"},
            {"scene": 5, "timecode": "0:22 - 0:27", "duration_sec": 5, "visual_action": "Hold summary card + post-specific DM trigger.", "audio_script": f"Comment {post_kw} once links are confirmed.", "on_screen_text": f"COMMENT '{post_kw}'"},
        ]
        _total_words = sum(len(s["audio_script"].split()) for s in _reel_storyboard)
        _total_sec = sum(s["duration_sec"] for s in _reel_storyboard)
        _wps = round(_total_words / max(1, _total_sec), 2)

        next_post_anatomy = {
            "format": "Blocked Draft Template: 5-Slide Buyer Check Carousel (4:5) | Follow-Up Demo Reel (9:16)",
            "aspect_ratio": "1080 x 1350 px (Carousel) | 1080 x 1920 px (Reel)",
            "hook_duration": "Slide 1 / 0:00–0:02: Specific buyer question — skip animated logo intro",
            "pacing": f"Draft Reel script: {_total_words} words / {_total_sec}s = {_wps} words/sec (<= 2.8 rule)",
            "audio_strategy": "Silent crisp Typography Carousel | Voiceover + licensed audio for Reel",
            "on_screen_text": "Top 35% safe zone with verified SKU detail",
            "color_aesthetic": "Natural daylight, unretouched finish",
            "thumbnail_cover": f"@{handle} Product Buyer Check Cover (Pending verified SKU photo)",
            "cta_architecture": f"Comment '{post_kw}' (distinct from bio keyword '{bio_kw}')",
        }

        pattern_intel = {
            "capacity_note": f"Cadence planned at ~3 feed posts/wk + Stories. All items remain BLOCKED until @{handle} confirms SKUs, ₹ prices & claims.",
            "algorithmic_winning_patterns": [
                {"pattern_name": "Visual 3-check buyer guide", "source_label": "Simulated sample clue", "retention_metric": f"Top sample {top_type}: {top_pct:.2f}% interacted / {top_save:.2f}% saves", "algorithmic_mechanic": "Concrete numbered checks drive higher bookmarking than brand slogans."},
            ],
            "retention_failure_patterns": [
                {"failure_name": "Static image without specs or CTA", "source_label": "Simulated sample clue", "drop_off_metric": f"Bottom sample {bot_type}: {bot_pct:.2f}% interacted", "remediation": f"Add concrete specs & end with '{post_kw}' keyword CTA."},
            ],
        }

        working_ips = [
            {"ip_title": f"3 Visual Checks Before You Buy ({b_name})", "source_label": "Template Series (Blocked)", "series_premise": "Turn a single hero SKU into 3 visual inspection points buyers can check before ordering.", "target_er_pct": "Baseline pending live Insights", "recommended_cadence": "Post 1/wk (Hold until SKUs entered)", "first_episode_concept": f"[Insert Hero SKU & ₹ price]: 3 real visual checks + DM '{post_kw}'."},
            {"ip_title": "Daylight Real-Use Check", "source_label": "Template Series (Blocked)", "series_premise": "Show real product performance in ordinary light and everyday settings.", "target_er_pct": "Baseline pending live Insights", "recommended_cadence": "Post 2/wk (Requires verified claims + shoot)", "first_episode_concept": "Unedited daylight texture, scale, and honest care test."},
        ]

        market_trends = [
            {"trend_title": "Spec & Proof Skepticism", "consumer_behavior": "Online buyers ignore vague marketing claims unless backed by visible specs, pricing, and clear return info.", "growth_opportunity": "Lead with exact product parameters and transparent photography."},
        ]

        brand_positioning = {
            "current_perception": f"{b_name} (@{handle}) — {cat_label} brand (connect live bio & catalog inputs to personalize further).",
            "competitor_landscape": f"Benchmarked peers: {default_peers_str} (connect live Graph API to verify counts & rates).",
            "brand_white_space": f"Proof-First Clarity in {cat_label}: showing real product details, transparent pricing & buyer checks upfront.",
            "monopoly_wedge": "Establish verified 48h baseline metrics across 2–3 real posts after catalog input before setting growth targets.",
        }

        icp_profile = {
            "persona_name": f"Composite Persona: Value-Focused {cat_label} Buyer (Illustrative only)",
            "roles": ["Quality-First Online Shopper", "Informed Repeat Buyer", "Considered Gifter"],
            "demographics": "Verify exact age, gender & top city split via Instagram Insights & order exports",
            "income_level": "Verify customer AOV & repeat rate via store analytics",
            "psychographics": [
                "Compares specs, materials/ingredients, and reviews before ordering",
                "Distrusts unverified hype and exaggerated percentage claims",
            ],
            "buying_triggers": ["Clear need or replacement trigger", "Gift / occasion calendar", "Seeing honest proof on Reels/Carousels"],
            "core_objections": worry_list,
        }

        stp_framework = {
            "segmentation": [
                {"segment": "First-Time Skeptical Shoppers", "profile": "Comparing online specs & pricing before ordering", "wardrobe_need": "Hero SKU clarity + entry starter option."},
                {"segment": "Repeat / High-Intent Buyers", "profile": "Familiar buyers ready for complementary pairings", "wardrobe_need": "Verified bundles & restock alerts."},
            ],
            "targeting": "Confirm real customer demographics in Insights before tightening paid segments.",
            "positioning_statement": f"For careful buyers in {cat_label}, {b_name} delivers verified product clarity and honest daylight proof (pending catalog confirmation).",
        }

        desire_elements = [
            {"requirement_tier": "Mandatory Gate", "element": "Verified Product List, Variants & ₹ Prices", "why_buyers_demand_it": "Prevents broken promises or inaccurate links.", "execution_spec": f"Do not queue until @{handle}'s SKUs, prices & live /products/ links are supplied."},
            {"requirement_tier": "Mandatory Gate", "element": "Verified Claims & Care/Usage Notes", "why_buyers_demand_it": "Eliminates compliance risk and comment skepticism.", "execution_spec": "Confirm material/ingredient %, testing proof & return policy before publishing."},
        ]

        brand_voice = {
            "tone_words": ["Clear", "Grounded", "Specific", "Zero hype"],
            "language_policy": "Plain English prioritizing verifiable product facts over superlatives.",
            "emoji_rule": "Max 1–2 functional icons (e.g. 🔗 📍); never exclamation spam.",
            "good_caption_example": f"[DRAFT — Verify SKU & ₹ Price]\n3 checks before choosing [Verified Hero SKU — ₹__].\n1. [Verified spec/material].\n2. [Real usage detail].\n3. [Clear care/return rule].\nComment '{post_kw}' for verified link.",
            "bad_caption_example": "OMG BEST EVER!! Unbeatable results, everyone loves it!! Link in bio!!",
        }

        conversion_baselines = [
            {"metric": "Monthly Tracked IG Link Clicks", "current_baseline": "Needs Input (Connect GA4 + Bio/DM UTMs)", "target_q1_2027": "Capture 2–3 verified post baseline first"},
            {"metric": "DM-to-Order Conversion Rate", "current_baseline": "Needs Input (Connect DM link UTMs)", "target_q1_2027": "Capture 2–3 verified post baseline first"},
        ]

        agent_approval_rules = {
            "autonomous_allowed": ["Prepare blocked post templates flagged with missing SKU, price & claim fields"],
            "human_approval_required": [
                "Supplying verified SKU names, variants, exact ₹ prices & live URLs (blocks queue until provided)",
                "Verifying claims, customer consent, pricing promos & paid ad budgets",
            ],
        }

        _caption_draft = (
            "[DRAFT TEMPLATE — BLOCKED UNTIL VERIFIED SKU, PRICE & CLAIMS ARE SUPPLIED]\n\n"
            f"3 visual checks before buying {hero_sku_ph}.\n"
            "1. [Verified spec / material / ingredient check].\n"
            "2. [Real daylight scale / usage test].\n"
            "3. [Clear variant, size or care requirement].\n\n"
            f"Comment '{post_kw}' once live product links are confirmed (separate from bio '{bio_kw}')."
        )
        _pre_flight_gates = [
            {"gate": "1. Data-Sufficiency Gate (Product List & Prices)", "status": "BLOCKED — NEEDS INPUT", "detail": f"Cannot schedule: @{handle} SKU catalog, verified ₹ prices & product URLs are missing."},
            {"gate": "2. Verified Claims & Specs Gate", "status": "BLOCKED — NEEDS INPUT", "detail": "Material/ingredient/performance claims must be supplied and confirmed before drafting live copy."},
            {"gate": "3. Live Post History & Baseline", "status": "NEEDS INSIGHTS / EXPORT", "detail": f"Metrics reflect a {_post_count}-item simulated sample until live Insights connects."},
            {"gate": "4. Reel Script Pacing Check", "status": "PASS (Template Pacing)", "detail": f"Draft script: {_total_words} words / {_total_sec}s = {_wps} wps (<= 2.8 max)."},
        ]

        next_post_plan = {
            "selected_episode": f"3 Visual Checks ({b_name}) — Blocked Until Intake Sign-Off",
            "title": f"[Blocked Template] 3 Checks Before Buying {b_name}",
            "owner_card": {
                "post_this": f"HOLD / DO NOT QUEUE YET: 5-Slide Buyer Check Carousel template for @{handle} ({hero_sku_ph}; Comment '{post_kw}').",
                "why": f"Simulated {cat_label} sample puts {top_type} ahead ({top_pct:.2f}% interacted / {top_save:.2f}% saves vs {bot_pct:.2f}% {bot_type}) while solving upfront buyer uncertainty.",
                "expected_result": "Once unlocked and published, log first 48h baseline (saves, DMs, clicks & orders) over 2–3 real posts before locking numeric targets.",
                "what_we_need_from_you": (
                    f"Website pre-filled {len(web_products)} SKU(s). Fill remaining claims/policies in the Intake Table below."
                    if has_web_skus
                    else f"Fill the 5-row Intake Table below (@{handle} SKUs, verified ₹ prices, links & verified product claims)."
                ),
            },
            "owner_intake_form": owner_intake_form_else,
            "product_tags": "[Needs Input: Supply verified hero SKU URLs before tagging]",
            "goal_metric": "Locked pending data input — capture 48h baseline once real SKUs launch.",
            "why_this_post": "Structured buyer check carousels turn passive scrollers into saves and high-intent DMs without risky invented claims.",
            "target_segment": f"Quality-First {cat_label} Shoppers",
            "product_featured": hero_sku_ph,
            "target_customer_occasion": "Online shoppers evaluating product specs, fit/texture & value before ordering.",
            "format": "Blocked Draft: 5-Slide Buyer Check Carousel (4:5) | Follow-Up Demo Reel (9:16)",
            "pillar": "Buyer Checklists & How-To Guides",
            "hook_summary": "3 concrete visual checks shoppers should inspect before checkout.",
            "proof_element": "Close-up verified product details + daylight comparison + clear price/variant table.",
            "body_summary": "5-slide buyer guide + variant matching + verified link DM.",
            "visual_direction": "Natural daylight stills or unedited window-light video.",
            "post_time_slot": "Blocked — confirm optimal times after Insights connects",
            "avoid_list": "Unsourced claims, invented ratings/customer counts, generic filler, unverified stock or prices.",
            "success_target": "Blocked on input: log 48h baseline after catalog verifies; lock targets after 2–3 live posts.",
            "boost_trigger": "ONLY after catalog verifies, Insights/site tracking confirm, and 2–3 real posts set an organic baseline.",
            "pinned_comment": f"[Template] Comment '{post_kw}' once verified links & prices are loaded.",
            "carousel_auto_publish_tier": {
                "tier_label": "Blocked Carousel Draft — Requires Verified SKU List, ₹ Prices & Claims",
                "scheduled_slot": "BLOCKED (Needs Input: Product List, Prices & Claims)",
                "slides": [
                    {"slide": 1, "headline": f"Before You Order {b_name}: 3 Visual Checks", "visual": "Clean daylight product still + placeholder SKU & verified price badge."},
                    {"slide": 2, "headline": "Check 1: Real Materials / Ingredients & Specs", "visual": "Close-up detail highlighting verified spec & origin."},
                    {"slide": 3, "headline": "Check 2: How It Looks & Works in Natural Light", "visual": "Unretouched scale/usage still showing honest everyday appearance."},
                    {"slide": 4, "headline": "Check 3: Variant / Size & Care Fit", "visual": "Clear variant guide and verified return/care summary."},
                    {"slide": 5, "headline": f"Save These Checks + Comment '{post_kw}'", "visual": f"Checklist recap + post keyword '{post_kw}' (distinct from bio keyword '{bio_kw}')."},
                ],
            },
            "creator_shoot_tier_label": "Follow-Up Demo Reel Template (Requires Verified Claims + Shoot)",
            "target_objective": "Unlock baseline capture once catalog & claims verify",
            "pacing_spec": f"Template pacing: {_total_words} words / {_total_sec}s ({_wps} wps <= 2.8 max)",
            "hook_scene": f"0:00–0:02: Hold {b_name} SKU in daylight — 'Three things to check first.'",
            "storyboard": _reel_storyboard,
            "caption_copy": _caption_draft,
            "alt_text_seo": f"@{handle} buyer check carousel draft — pending verified SKU, price & spec details.",
            "cta_keyword": post_kw,
            "owner_approval_checks": [
                {"check": "Product List, Variants & Verified ₹ Prices", "status": "BLOCKED — NEEDS INPUT", "detail": f"Required before publishing: supply @{handle}'s real product list, ₹ prices & live URLs."},
                {"check": "Verified Product Claims & Policies", "status": "BLOCKED — NEEDS INPUT", "detail": "Confirm material/ingredient specs, testing evidence & return policy."},
                {"check": "Instagram Insights / Real Posts", "status": "NEEDS REAL DATA", "detail": f"Audit currently uses a {_post_count}-item simulated category sample."},
                {"check": "Scheduling Lock", "status": "BLOCKED FROM AUTO-QUEUE", "detail": "All calendar rows remain blocked until catalog & claims inputs are supplied."},
            ],
            "pre_flight_gates": _pre_flight_gates,
            "pre_flight_checks": [f"[{g['status']}] {g['gate']}: {g['detail']}" for g in _pre_flight_gates],
            "dm_automation_spec": {
                "trigger_word": post_kw,
                "instant_response": (
                    f"[HOLD UNTIL INTAKE SIGNED OFF FOR @{handle}]\n\n"
                    f"Deliver verified product link ({hero_sku_url}), exact variant/price table & care/return guidance once approved."
                ),
            },
            "story_support_plan": {
                "frame_1": "Poll Sticker (Blocked until SKU verified): 'Which variant or use-case should we break down next?'",
                "frame_2": f"Direct Link Sticker to verified product page (distinct from bio '{bio_kw}')",
            },
            "success_metrics_48h": {
                "baseline_rule": "Blocked on catalog input; log saves, DMs, clicks & orders once live.",
                "save_rate_log": "Log 48h saves / views once live",
                "dm_keyword_replies_log": f"Log '{post_kw}' DMs vs bio '{bio_kw}'",
                "link_clicks_log": "Log UTM clicks to verified URLs",
                "cart_and_orders_log": "Log attributed carts & orders",
            },
        }

        _blocked_status = "Blocked (Needs SKU, Price & Claims)" if not gate_passed else "Needs 1-Click Approval"
        _can_sched = bool(gate_passed)
        content_calendar = [
            {"day": "Day 1 (Tue)", "scheduled_time": "TBD (Test Slot)", "format": "Carousels", "series": "3 Visual Checks", "pillar": "Buyer Checklists", "tier": "Needs Catalog Input", "hero_sku": hero_sku_ph, "hook": "3 visual checks to inspect before ordering online.", "caption": "Locked until SKU, ₹ price & specs verify.", "cta": f"Comment '{post_kw}'", "goal_target": "Log 48h baseline once live", "result_vs_target": "Supply Catalog -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 2 (Wed)", "scheduled_time": "TBD (Evening)", "format": "Stories", "series": "Stories Pulse", "pillar": "Buyer Q&A", "tier": "Stories (Needs URL)", "hero_sku": entry_sku_ph, "hook": "Quick buyer preference poll + verified entry link.", "caption": "Locked until product link & ₹ price verify.", "cta": "Poll + Link Sticker", "goal_target": "Log 24h replies & link CTR once live", "result_vs_target": "Verify Link -> Post Story -> Log 24h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 4 (Fri)", "scheduled_time": "TBD (Test Slot)", "format": "Reels", "series": "Daylight Real-Use Check", "pillar": "Product Proof", "tier": "Needs Shoot + Claims", "hero_sku": hero_sku_ph, "hook": "Unretouched daylight texture, scale & everyday test.", "caption": "Locked until verified specs & test claims sign off.", "cta": f"Comment '{post_kw}' + IG Tags", "goal_target": "Log 48h 3s hold, saves & clicks", "result_vs_target": "Verify Claims + Shoot -> Log 48h", "status": _blocked_status, "can_schedule": False, "requires_approval": True},
            {"day": "Day 6 (Sun)", "scheduled_time": "TBD (Evening)", "format": "Carousels", "series": "3 Visual Checks", "pillar": "Variant Guide", "tier": "Needs Catalog Input", "hero_sku": entry_sku_ph, "hook": "How to pick the right entry variant without guesswork.", "caption": "Locked until variant list & ₹ price verify.", "cta": "IG Tags + Post Keyword", "goal_target": "Log 48h saves & entry-SKU clicks", "result_vs_target": "Supply Variants -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 8 (Tue)", "scheduled_time": "TBD (Test Slot)", "format": "Carousels", "series": "Care & Longevity", "pillar": "Craft & Care", "tier": "Needs QA Sign-off", "hero_sku": hero_sku_ph, "hook": "Care, storage & maintenance guide to make products last.", "caption": "Locked until verified care instructions are supplied.", "cta": "Save Guide + Verified Link", "goal_target": "Log 48h saves & compare vs Day 1", "result_vs_target": "Verify Care -> Approve -> Log 48h", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
            {"day": "Day 9 (Wed)", "scheduled_time": "TBD (Evening)", "format": "Stories", "series": "Consent-Gated Proof", "pillar": "Customer Proof", "tier": "Stories (Consent Gate)", "hero_sku": "[Verified Customer Look — TBC]", "hook": "Customer story held until signed written consent.", "caption": "Requires written customer release + product SKU confirmation.", "cta": "Link Sticker", "goal_target": "Log 24h completion & link CTR", "result_vs_target": "Consent Gate -> Unlock", "status": "Blocked (Consent + Catalog Needed)", "can_schedule": False, "requires_approval": True},
            {"day": "Day 11 (Fri)", "scheduled_time": "TBD (Test Slot)", "format": "Reels", "series": "Daylight Real-Use Check", "pillar": "Pairing & Routine", "tier": "Needs Shoot + SKUs", "hero_sku": "[2-Item Pairing — TBC]", "hook": "Two core pieces styled/used together across two settings.", "caption": "Locked until both SKUs, ₹ prices & links verify.", "cta": "IG Tags + Post Keyword", "goal_target": "Log 48h saves & multi-SKU clicks", "result_vs_target": "Verify SKUs + Shoot -> Log 48h", "status": _blocked_status, "can_schedule": False, "requires_approval": True},
            {"day": "Day 13 (Sun)", "scheduled_time": "TBD (Evening)", "format": "Stories", "series": "Stories Pulse", "pillar": "FAQ & Returns", "tier": "Stories (Needs Policy)", "hero_sku": "[Support / Exchange Clarity — TBC]", "hook": "Delivery, exchange & support answers in 2 quick frames.", "caption": "Locked until ops SLAs & policies verify.", "cta": "Link Sticker", "goal_target": "Log 24h link CTR & DM replies", "result_vs_target": "Verify Policy -> Post Story", "status": _blocked_status, "can_schedule": _can_sched, "requires_approval": True},
        ]

        paid_performance = {
            "whitelisting_criteria": "HOLD: Boost only after verified catalog, active conversion tracking, and 2–3 real posts establish an organic baseline.",
            "daily_test_budget": "Modest ₹500–₹1,000/day test once organic baseline confirms",
            "targeting_audiences": ["Broad + past verified site buyers", "90-day Instagram engagers"],
            "target_roas": "Compute your margin break-even return floor before launching any ad",
            "fatigue_threshold": "Stop if return sits below break-even floor or frequency exceeds 2.2",
        }

    _ph_scan = scan_publish_placeholders(next_post_plan)
    next_post_plan["publish_placeholder_scan"] = _ph_scan
    if not is_curated_rr and isinstance(next_post_plan.get("pre_flight_gates"), list):
        next_post_plan["pre_flight_gates"].append({
            "gate": "5. Pre-Publish Placeholder Scan",
            "status": _ph_scan["status"],
            "detail": (
                f"Blocked until draft tokens removed: {', '.join(_ph_scan['blocked_tokens'])}"
                if not _ph_scan["publish_ready"]
                else "Clean — zero unedited placeholders detected in draft slides, caption or DM."
            ),
        })

    return {
        "data_sufficiency": data_sufficiency,
        "bio_keyword": bio_kw,
        "post_keyword": post_kw,
        "calendar_guardrails_note": calendar_guardrails_note,
        "keyword_intelligence": keyword_intel,
        "product_intelligence": product_intel,
        "content_strategy": content_strategy,
        "next_post_anatomy": next_post_anatomy,
        "pattern_identification": pattern_intel,
        "working_content_ips": working_ips,
        "market_trends": market_trends,
        "brand_positioning": brand_positioning,
        "icp_profile": icp_profile,
        "stp_framework": stp_framework,
        "customer_desire_elements": desire_elements,
        "brand_voice": locals().get("brand_voice") or {},
        "conversion_baselines": locals().get("conversion_baselines") or [],
        "agent_approval_rules": locals().get("agent_approval_rules") or {},
        "suggestive_next_post_plan": next_post_plan,
        "content_calendar_14_day": content_calendar,
        "paid_performance_marketing": paid_performance,
        "plain_english_glossary": (
            "Public % Interacted = (Likes + Comments) / Followers (observed public engagement) • "
            "Est. Total % Interacted = Includes guessed Saves + Shares (no live API) • "
            "Saved for Later = Bookmarks / Est. Views (proxy for buying interest) • "
            "Ready Without Shoot (Tier A) = Carousel/Story from existing studio stills (approved before queue) • "
            "Needs Production (Tier B) = Needs filming or stock check • "
            "Content Type = Topic focus (Education, Product, Craft, Proof) • "
            "Tracked Orders / Ad Return = Sales tracked from ads & ₹ earned per ₹1 spent."
        ),
    }
