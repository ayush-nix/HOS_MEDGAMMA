'use client'
import { useRouter } from "next/navigation";

export default function useLogut () {
 const router = useRouter()
 const handleLogout = (url: string)=> {
  router.push(url)
 }
    return {handleLogout}
}