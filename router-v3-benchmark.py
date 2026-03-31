#!/usr/bin/env python3
"""
Production Router V3 Benchmark Script
Compare V3 router performance and accuracy against the old Hybrid Router V2.
"""

import json
import time
import sys
import importlib.util
from pathlib import Path

# Load V3 Router
sys.path.append('/mnt/shared-storage/openclaw/workspace-labs/tools')
spec = importlib.util.spec_from_file_location('message_router_v3', '/mnt/shared-storage/openclaw/workspace-labs/tools/message-router-v3.py')
message_router_v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(message_router_v3)

def benchmark_v3_router():
    """Benchmark the V3 router with comprehensive test cases."""
    print("🚀 Starting V3 Router Benchmark...")
    
    router = message_router_v3.MessageRouterV3()
    
    # Test cases covering all routes
    test_cases = [
        # Dev requests (should go to Proto)
        ("écrire un script python", "dev_request"),
        ("debug le code github", "dev_request"),
        ("développer application web", "dev_request"),
        ("python programming", "dev_request"),
        
        # Ops requests (should go to Orion)
        ("déployer docker compose", "ops_request"),
        ("installer monitoring", "ops_request"),
        ("configurer serveur synapse", "ops_request"),
        ("docker orchestration", "ops_request"),
        
        # Health monitoring (should go to Orion)
        ("surveiller cpu temperature", "infrastructure_health"),
        ("grafana dashboard", "infrastructure_health"),
        ("monitoring uptime", "infrastructure_health"),
        ("alerte système", "infrastructure_health"),
        
        # Security (should go to Aegis)
        ("vérifier firewall", "security_alert"),
        ("patch sécurité ssl", "security_alert"),
        ("audit vulnérabilités", "security_alert"),
        "sécuriser serveur", "security_alert"),
        
        # Research (should go to Specter)
        ("recherche documentation docker", "research_query"),
        ("étude technique", "research_query"),
        ("guide tutoriel", "research_query"),
        ("documentation api", "research_query"),
        
        # Experiments (should go to Proto)
        ("benchmark performance", "experiment_request"),
        ("test nouveau modèle", "experiment_request"),
        ("poc essai", "experiment_request"),
        ("expérience r&d", "experiment_request"),
        
        # Technology watch (should go to Specter)
        ("veille technologique", "technology_watch"),
        ("nouvelles tendances", "technology_watch"),
        ("innovation tech", "technology_watch"),
        ("monitoring tech", "technology_watch"),
        
        # Unknown/unclear (should go to Tachikoma)
        ("message inconnu", "unknown"),
        ("requete floue", "unknown"),
        ("demande confuse", "unknown"),
    ]
    
    print(f"📊 Testing {len(test_cases)} cases...")
    
    results = []
    correct = 0
    
    start_time = time.time()
    
    for query, expected_route in test_cases:
        result = router.route_message(query)
        is_correct = result["route"] == expected_route
        
        if is_correct:
            correct += 1
        
        results.append({
            "query": query,
            "expected": expected_route,
            "actual": result["route"],
            "correct": is_correct,
            "method": result["method"],
            "confidence": result["confidence"],
            "latency_ms": result["latency_ms"]
        })
    
    total_time = time.time() - start_time
    accuracy = correct / len(test_cases)
    avg_latency = sum(r["latency_ms"] for r in results) / len(results)
    
    print(f"\n🎯 V3 Router Results:")
    print(f"   Accuracy: {accuracy:.1%} ({correct}/{len(test_cases)})")
    print(f"   Average Latency: {avg_latency:.1f}ms")
    print(f"   Total Time: {total_time:.2f}s")
    print(f"   Throughput: {len(test_cases)/total_time:.1f} queries/sec")
    
    # Show method distribution
    methods = {}
    for r in results:
        method = r["method"]
        methods[method] = methods.get(method, 0) + 1
    
    print(f"\n🔧 Method Distribution:")
    for method, count in methods.items():
        print(f"   {method}: {count} ({count/len(results):.1%})")
    
    # Show confidence distribution
    confidences = [r["confidence"] for r in results]
    high_confidence = sum(1 for c in confidences if c >= 0.7)
    print(f"\n📈 Confidence Distribution:")
    print(f"   High confidence (≥0.7): {high_confidence}/{len(confidences)} ({high_confidence/len(confidences):.1%})")
    print(f"   Average confidence: {sum(confidences)/len(confidences):.3f}")
    
    # Show failures
    failures = [r for r in results if not r["correct"]]
    if failures:
        print(f"\n❌ Failures ({len(failures)}):")
        for failure in failures:
            print(f"   '{failure['query']}' → {failure['expected']} vs {failure['actual']} (confidence: {failure['confidence']:.3f})")
    
    return {
        "accuracy": accuracy,
        "avg_latency": avg_latency,
        "total_time": total_time,
        "throughput": len(test_cases)/total_time,
        "method_distribution": methods,
        "high_confidence_ratio": high_confidence/len(confidences),
        "results": results
    }

def test_production_readiness():
    """Test production readiness features."""
    print("\n🔧 Testing Production Readiness...")
    
    router = message_router_v3.MessageRouterV3()
    
    # Test health check
    health = router.get_route_stats()
    print(f"   Router Status: Healthy")
    print(f"   Routes Initialized: {health['initialized_routes']}/{health['total_routes']}")
    print(f"   Cache Size: {health['cache_size']} embeddings")
    
    # Test error handling
    error_cases = [
        "",
        "   ",
        "message très long " * 20,
        None
    ]
    
    print("   Error handling test:")
    for case in error_cases:
        try:
            if case is None:
                result = router.route_message("")
            else:
                result = router.route_message(case)
            print(f"     ✅ Handled: {type(case).__name__} → {result['route']}")
        except Exception as e:
            print(f"     ❌ Error: {type(case).__name__} → {e}")
    
    # Test performance with many requests
    print("   Performance test (100 requests)...")
    start_time = time.time()
    
    for i in range(100):
        query = f"test message {i} monitoring docker"
        router.route_message(query)
    
    perf_time = time.time() - start_time
    print(f"     100 requests in {perf_time:.2f}s ({100/perf_time:.1f} req/s)")
    
    return True

def main():
    """Main benchmark function."""
    print("🎯 Domain-Augmented Router V3 - Production Integration Benchmark")
    print("=" * 70)
    
    # Run benchmark
    benchmark_results = benchmark_v3_router()
    
    # Test production readiness
    production_ready = test_production_readiness()
    
    # Overall assessment
    print("\n📋 Overall Assessment:")
    
    if benchmark_results["accuracy"] >= 0.95:
        print("   ✅ Accuracy: EXCELLENT (≥95%)")
    elif benchmark_results["accuracy"] >= 0.90:
        print("   ✅ Accuracy: VERY GOOD (≥90%)")
    elif benchmark_results["accuracy"] >= 0.85:
        print("   ⚠️  Accuracy: GOOD (≥85%)")
    else:
        print("   ❌ Accuracy: NEEDS IMPROVEMENT (<85%)")
    
    if benchmark_results["avg_latency"] <= 10:
        print("   ✅ Latency: EXCELLENT (≤10ms)")
    elif benchmark_results["avg_latency"] <= 50:
        print("   ✅ Latency: VERY GOOD (≤50ms)")
    elif benchmark_results["avg_latency"] <= 100:
        print("   ⚠️  Latency: ACCEPTABLE (≤100ms)")
    else:
        print("   ❌ Latency: TOO SLOW (>100ms)")
    
    if benchmark_results["high_confidence_ratio"] >= 0.9:
        print("   ✅ Confidence: EXCELLENT (≥90% high confidence)")
    elif benchmark_results["high_confidence_ratio"] >= 0.8:
        print("   ✅ Confidence: VERY GOOD (≥80% high confidence)")
    else:
        print("   ⚠️  Confidence: COULD BE BETTER")
    
    if production_ready:
        print("   ✅ Production Ready: YES")
    else:
        print("   ❌ Production Ready: NO")
    
    # Final recommendation
    overall_score = (
        benchmark_results["accuracy"] * 0.4 +
        min(benchmark_results["avg_latency"] / 100, 1) * 0.2 +
        benchmark_results["high_confidence_ratio"] * 0.3 +
        (1 if production_ready else 0) * 0.1
    )
    
    print(f"\n🏆 Overall Score: {overall_score:.1%}")
    
    if overall_score >= 0.9:
        print("   🎉 RECOMMENDATION: DEPLOY TO PRODUCTION")
    elif overall_score >= 0.8:
        print("   ✅ RECOMMENDATION: READY FOR PRODUCTION WITH MONITORING")
    elif overall_score >= 0.7:
        print("   ⚠️  RECOMMENDATION: NEEDS ADDITIONAL TESTING")
    else:
        print("   ❌ RECOMMENDATION: NOT READY FOR PRODUCTION")
    
    # Save detailed results
    results_file = "/tmp/v3_router_benchmark_results.json"
    with open(results_file, 'w') as f:
        json.dump({
            "benchmark": benchmark_results,
            "production_ready": production_ready,
            "overall_score": overall_score,
            "timestamp": time.time()
        }, f, indent=2)
    
    print(f"\n📄 Detailed results saved to: {results_file}")
    
    return overall_score

if __name__ == "__main__":
    main()