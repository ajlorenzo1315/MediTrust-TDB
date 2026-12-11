import {HDNodeWallet} from 'ethers';
// Public deterministic credentials, strictly for the isolated academic networks.
export const DEMO_MNEMONIC='test test test test test test test test test test test junk';
export const demoWallet=(index,provider)=>HDNodeWallet.fromPhrase(DEMO_MNEMONIC,undefined,`m/44'/60'/0'/0/${index}`).connect(provider||null);
export const localSigning=process.env.LOCAL_SIGNING==='1';
export async function signerFor(provider,actor){
 if(!localSigning)return provider.getSigner(actor.address);
 const wallet=demoWallet(actor.index,provider);
 if(wallet.address.toLowerCase()!==actor.address.toLowerCase())throw Error('Demo account mismatch');
 return wallet;
}
