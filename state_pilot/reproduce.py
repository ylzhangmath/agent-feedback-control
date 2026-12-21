"""Regenerate results from the bundled, de-identified feature tables, then test."""
import sys,unittest
import evaluate,audit_pairs,controlled,test_pilot
if __name__=="__main__":
    evaluate.main()
    audit_pairs.run()
    controlled.run()
    suite=unittest.defaultTestLoader.loadTestsFromModule(test_pilot)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
