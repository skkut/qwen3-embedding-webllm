#!/usr/bin/env python3
"""Instrument the wasm-runtime sources to trace VM function resolution + calls.

Adds fprintf(stderr, ...) lines to:
  - tvm-ffi  ffi/extra/library_module.cc   (LibraryModuleObj::GetFunction + closure)
  - tvm      runtime/vm/executable.cc      (VMExecutable::GetFunction)
  - tvm      runtime/vm/vm.cc              (GetClosureInternal closures + InvokeBytecode)

Run: python3 instrument-libmod.py   (in WSL, paths are /home/ksara/mlc-llm-src/...)
Re-run is idempotent (marker-based replace).
"""
import re

TVM_FFI = "/home/ksara/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi"
TVM = "/home/ksara/mlc-llm-src/3rdparty/tvm"

# ---------------------------------------------------------------- library_module.cc
lm_path = f"{TVM_FFI}/src/ffi/extra/library_module.cc"
lm_src = open(lm_path, encoding="utf-8").read()

lm_old = """    if (faddr != nullptr) {
      return ffi::Function::FromPacked([faddr, self_strong_ref](ffi::PackedArgs args,
                                                                ffi::Any* rv) {
        TVM_FFI_ICHECK_LT(rv->type_index(), ffi::TypeIndex::kTVMFFIStaticObjectBegin);
        TVM_FFI_CHECK_SAFE_CALL((*faddr)(nullptr, reinterpret_cast<const TVMFFIAny*>(args.data()),
                                         args.size(), reinterpret_cast<TVMFFIAny*>(rv)));
      });
    }
    return std::nullopt;"""

lm_new = """    if (faddr != nullptr) {
      fprintf(stderr, "[LM] GetFunction(%s) -> %p\\n", name.c_str(), (void*)faddr);
      return ffi::Function::FromPacked([faddr, self_strong_ref, name](
                                           ffi::PackedArgs args, ffi::Any* rv) {
        fprintf(stderr, "[LM-CALL] %s nargs=%zu rv_type_index=%d\\n", name.c_str(),
                args.size(), static_cast<int>(rv->type_index()));
        TVM_FFI_ICHECK_LT(rv->type_index(), ffi::TypeIndex::kTVMFFIStaticObjectBegin);
        TVM_FFI_CHECK_SAFE_CALL((*faddr)(nullptr, reinterpret_cast<const TVMFFIAny*>(args.data()),
                                         args.size(), reinterpret_cast<TVMFFIAny*>(rv)));
        fprintf(stderr, "[LM-CALL-END] %s rv_type_index=%d\\n", name.c_str(),
                static_cast<int>(rv->type_index()));
      });
    }
    fprintf(stderr, "[LM] GetFunction(%s) -> MISS\\n", name.c_str());
    return std::nullopt;"""

if lm_old not in lm_src:
    print("library_module.cc: OLD BLOCK NOT FOUND — already instrumented or changed")
else:
    open(lm_path, "w", encoding="utf-8").write(lm_src.replace(lm_old, lm_new))
    print("library_module.cc: instrumented")

# ---------------------------------------------------------------- executable.cc
ex_path = f"{TVM}/src/runtime/vm/executable.cc"
ex_src = open(ex_path, encoding="utf-8").read()

ex_old = """ffi::Optional<ffi::Function> VMExecutable::GetFunction(const ffi::String& _name) {
  using SelfPtr = std::remove_cv_t<decltype(this)>;"""
ex_new = """ffi::Optional<ffi::Function> VMExecutable::GetFunction(const ffi::String& _name) {
  fprintf(stderr, "[EXEC] GetFunction(%s)\\n", _name.c_str());
  using SelfPtr = std::remove_cv_t<decltype(this)>;"""

if ex_old not in ex_src:
    print("executable.cc: OLD BLOCK NOT FOUND")
else:
    open(ex_path, "w", encoding="utf-8").write(ex_src.replace(ex_old, ex_new))
    print("executable.cc: instrumented")

# ---------------------------------------------------------------- vm.cc
vm_path = f"{TVM}/src/runtime/vm/vm.cc"
vm_src = open(vm_path, encoding="utf-8").read()

vm_old_1 = """  if (finfo.kind == VMFuncInfo::FuncKind::kVMFunc) {
    // NOTE: should not capture strong ref to self and avoid cyclic ref.
    auto impl = ffi::Function([gf_idx](ffi::PackedArgs args, ffi::Any* rv) {
      // Per convention, ctx ptr is a VirtualMachine*
      VirtualMachine* ctx_ptr = static_cast<VirtualMachine*>(args[0].cast<void*>());

      std::vector<RegType> inputs(args.size() - 1);"""
vm_new_1 = """  if (finfo.kind == VMFuncInfo::FuncKind::kVMFunc) {
    // NOTE: should not capture strong ref to self and avoid cyclic ref.
    auto impl = ffi::Function([gf_idx](ffi::PackedArgs args, ffi::Any* rv) {
      // Per convention, ctx ptr is a VirtualMachine*
      VirtualMachine* ctx_ptr = static_cast<VirtualMachine*>(args[0].cast<void*>());
      fprintf(stderr, "[VM-CALL] kVMFunc gf_idx=%d nargs=%zu\\n", gf_idx, args.size());

      std::vector<RegType> inputs(args.size() - 1);"""

vm_old_2 = """    auto impl = ffi::Function([this, finfo, tir_func](ffi::PackedArgs args, ffi::Any* rv) {
      // Per convention, ctx ptr is a VirtualMachine*
      VirtualMachine* ctx_ptr = static_cast<VirtualMachine*>(args[0].cast<void*>());
      TVM_FFI_ICHECK(ctx_ptr == this);
      TVM_FFI_ICHECK_EQ(args.size() - 1, finfo.num_args)"""
vm_new_2 = """    auto impl = ffi::Function([this, finfo, tir_func](ffi::PackedArgs args, ffi::Any* rv) {
      // Per convention, ctx ptr is a VirtualMachine*
      VirtualMachine* ctx_ptr = static_cast<VirtualMachine*>(args[0].cast<void*>());
      fprintf(stderr, "[VM-CALL] kVMTIR %s nargs=%zu rv_type_index=%d\\n", finfo.name.c_str(),
              args.size(), static_cast<int>(rv->type_index()));
      TVM_FFI_ICHECK(ctx_ptr == this);
      TVM_FFI_ICHECK_EQ(args.size() - 1, finfo.num_args)"""

vm_old_3 = """RegType VirtualMachineImpl::InvokeBytecode(Index gf_idx, const std::vector<RegType>& args) {
  const VMFuncInfo& gfunc = exec_->func_table[gf_idx];
  TVM_FFI_ICHECK(gfunc.kind == VMFuncInfo::FuncKind::kVMFunc);"""
vm_new_3 = """RegType VirtualMachineImpl::InvokeBytecode(Index gf_idx, const std::vector<RegType>& args) {
  const VMFuncInfo& gfunc = exec_->func_table[gf_idx];
  fprintf(stderr, "[VM-INVOKE] %s nargs=%zu\\n", gfunc.name.c_str(), args.size());
  TVM_FFI_ICHECK(gfunc.kind == VMFuncInfo::FuncKind::kVMFunc);"""

for tag, old, new in [("vm.cc kVM closure", vm_old_1, vm_new_1),
                      ("vm.cc kVMTIR closure", vm_old_2, vm_new_2),
                      ("vm.cc InvokeBytecode", vm_old_3, vm_new_3)]:
    if old not in vm_src:
        print(f"{tag}: OLD BLOCK NOT FOUND")
    else:
        vm_src = vm_src.replace(old, new)
        print(f"{tag}: instrumented")

open(vm_path, "w", encoding="utf-8").write(vm_src)
print("done")
