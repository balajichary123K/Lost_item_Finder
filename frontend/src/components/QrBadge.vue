<template>
  <div class="flex flex-col items-center rounded-2xl border border-indigo-200 bg-gradient-to-b from-indigo-50/70 to-white p-4 text-center">
    <div class="mb-2 rounded-xl bg-white p-2 shadow-sm border border-slate-200">
      <img :src="qrDataUri" :alt="`QR for ${collectionCode}`" class="h-32 w-32 object-contain" />
    </div>
    <span class="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
      Reception Collection Code
    </span>
    <div class="mt-1 rounded-lg bg-slate-900 px-3.5 py-1.5 font-mono text-lg font-bold tracking-widest text-white">
      {{ collectionCode }}
    </div>
  </div>
</template>

<script setup>
defineProps({
  collectionCode: { type: String, required: true },
  qrDataUri: { type: String, required: true },
})
</script>
