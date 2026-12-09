// acvp-circl: runs NIST ACVP ML-DSA-44 vectors through cloudflare/circl, the
// library every Go client of the XDC PQ devnets uses (XDPoSChain, legacy XDC,
// geth, erigon, xOneGo). Prints one JSON summary line.
package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime/debug"

	"github.com/cloudflare/circl/sign/mldsa/mldsa44"
)

type test struct {
	TcID       int    `json:"tcId"`
	Seed       string `json:"seed"`
	Pk         string `json:"pk"`
	Sk         string `json:"sk"`
	Message    string `json:"message"`
	Context    string `json:"context"`
	Signature  string `json:"signature"`
	TestPassed *bool  `json:"testPassed"`
}
type group struct {
	TgID          int    `json:"tgId"`
	ParameterSet  string `json:"parameterSet"`
	Deterministic *bool  `json:"deterministic"`
	Interface     string `json:"signatureInterface"`
	PreHash       string `json:"preHash"`
	ExternalMu    bool   `json:"externalMu"`
	Tests         []test `json:"tests"`
}
type file struct {
	TestGroups []group `json:"testGroups"`
}

func h(s string) []byte { b, _ := hex.DecodeString(s); return b }

func load(dir, name string) file {
	var f file
	b, err := os.ReadFile(filepath.Join(dir, name+".json"))
	if err != nil {
		panic(err)
	}
	if err := json.Unmarshal(b, &f); err != nil {
		panic(err)
	}
	return f
}

type tally struct{ Pass, Fail, NA int }

func main() {
	dir := os.Args[1]
	res := map[string]*tally{}
	t := func(k string) *tally {
		if res[k] == nil {
			res[k] = &tally{}
		}
		return res[k]
	}
	var fails []string
	mark := func(k string, ok bool, id string) {
		if ok {
			t(k).Pass++
		} else {
			t(k).Fail++
			fails = append(fails, k+"#"+id)
		}
	}

	for _, g := range load(dir, "ML-DSA-keyGen-FIPS204").TestGroups {
		if g.ParameterSet != "ML-DSA-44" {
			continue
		}
		for _, c := range g.Tests {
			var seed [32]byte
			copy(seed[:], h(c.Seed))
			pk, sk := mldsa44.NewKeyFromSeed(&seed)
			mark("keyGen", bytes.Equal(pk.Bytes(), h(c.Pk)) && bytes.Equal(sk.Bytes(), h(c.Sk)), fmt.Sprint(c.TcID))
		}
	}
	for _, g := range load(dir, "ML-DSA-sigGen-FIPS204").TestGroups {
		if g.ParameterSet != "ML-DSA-44" {
			continue
		}
		pure := g.Interface == "external" && g.PreHash == "pure" && !g.ExternalMu
		for _, c := range g.Tests {
			id := fmt.Sprintf("%d/%d", g.TgID, c.TcID)
			if !pure {
				t("sigGen other interfaces").NA++
				continue
			}
			var pk mldsa44.PublicKey
			if err := pk.UnmarshalBinary(h(c.Pk)); err != nil {
				mark("sigGen", false, id)
				continue
			}
			// every sigGen output is a valid signature and must verify
			mark("sigGen output verifies", mldsa44.Verify(&pk, h(c.Message), h(c.Context), h(c.Signature)), id)
			if g.Deterministic != nil && *g.Deterministic {
				var sk mldsa44.PrivateKey
				if err := sk.UnmarshalBinary(h(c.Sk)); err != nil {
					mark("sigGen deterministic exact", false, id)
					continue
				}
				sig := make([]byte, mldsa44.SignatureSize)
				err := mldsa44.SignTo(&sk, h(c.Message), h(c.Context), false, sig)
				mark("sigGen deterministic exact", err == nil && bytes.Equal(sig, h(c.Signature)), id)
			}
		}
	}
	for _, g := range load(dir, "ML-DSA-sigVer-FIPS204").TestGroups {
		if g.ParameterSet != "ML-DSA-44" {
			continue
		}
		pure := g.Interface == "external" && g.PreHash == "pure" && !g.ExternalMu
		for _, c := range g.Tests {
			id := fmt.Sprintf("%d/%d", g.TgID, c.TcID)
			if !pure {
				t("sigVer other interfaces").NA++
				continue
			}
			var pk mldsa44.PublicKey
			got := false
			if err := pk.UnmarshalBinary(h(c.Pk)); err == nil {
				got = mldsa44.Verify(&pk, h(c.Message), h(c.Context), h(c.Signature))
			}
			mark("sigVer", got == *c.TestPassed, id)
		}
	}
	ver := "?"
	if bi, ok := debug.ReadBuildInfo(); ok {
		for _, d := range bi.Deps {
			if d.Path == "github.com/cloudflare/circl" {
				ver = d.Version
			}
		}
	}
	out, _ := json.Marshal(map[string]any{"library": "cloudflare/circl " + ver, "results": res, "failures": fails})
	fmt.Println(string(out))
}
